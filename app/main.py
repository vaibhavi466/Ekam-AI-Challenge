"""The two public endpoints. Logs never contain messages, rows or connection strings."""
import asyncio
import logging
import time
import urllib.request
from collections import OrderedDict
from contextlib import asynccontextmanager
from dataclasses import dataclass, field

from cryptography.fernet import Fernet
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

from app import config
from app.agent import HANDOFF_TEXT, Reply, answer
from app.database import Database
from app.llm import LLM
from app.schema import add_values, load_tables, render_card

logging.basicConfig(level=logging.INFO)
for noisy in ("httpx", "httpx2", "openai", "psycopg.pool"):
    logging.getLogger(noisy).setLevel(logging.ERROR)
log = logging.getLogger("ekam")


async def keep_awake() -> None:
    """Visit our own public address now and then, so the free host does not put us to sleep."""
    while True:
        await asyncio.sleep(config.KEEP_AWAKE_SECONDS)
        try:
            await asyncio.to_thread(urllib.request.urlopen, config.PUBLIC_URL, timeout=30)
        except OSError:
            log.warning("keep-awake visit failed")


@asynccontextmanager
async def lifespan(_: FastAPI):
    visits = asyncio.create_task(keep_awake()) if config.PUBLIC_URL else None
    yield
    if visits:
        visits.cancel()


app = FastAPI(lifespan=lifespan)
llm = LLM()
vault = Fernet(config.SOURCE_KEY or Fernet.generate_key())
MAX_SESSIONS = 5000


class ConnectRequest(BaseModel):
    db_url: str


class ChatRequest(BaseModel):
    source_id: str
    session_id: str
    message: str


@dataclass
class Source:
    db: Database
    card: str
    tables: dict[str, set[str]]  # table name -> its private columns


@dataclass
class Session:
    history: list[dict] = field(default_factory=list)
    lock: asyncio.Lock = field(default_factory=asyncio.Lock)


sources: dict[str, asyncio.Task] = {}
sessions: OrderedDict[tuple[str, str], Session] = OrderedDict()


async def build_source(db_url: str) -> Source:
    db = Database(db_url)
    await db.open()
    try:
        tables = await load_tables(db)
        try:
            async with asyncio.timeout(config.CONNECT_DEADLINE_SECONDS - 15):
                await add_values(db, tables)
        except TimeoutError:
            log.warning("value sampling timed out, using what we have")
        return Source(db, render_card(tables), {t.full_name.lower(): t.private for t in tables})
    except BaseException:
        await db.close()
        raise


async def get_source(source_id: str) -> Source:
    """Reuse a loaded source, or rebuild it from the encrypted source_id after a restart."""
    task = sources.get(source_id)
    if task is None or (task.done() and (task.cancelled() or task.exception())):
        db_url = vault.decrypt(source_id.encode()).decode()
        task = sources[source_id] = asyncio.create_task(build_source(db_url))
    return await asyncio.shield(task)


def get_session(source_id: str, session_id: str) -> Session:
    key = (source_id, session_id)
    session = sessions.setdefault(key, Session())
    sessions.move_to_end(key)
    if len(sessions) > MAX_SESSIONS:
        sessions.popitem(last=False)
    return session


@app.api_route("/", methods=["GET", "HEAD"])  # uptime checks use HEAD
async def health() -> dict:
    return {"status": "ok"}


@app.post("/connect")
async def connect(request: ConnectRequest) -> dict:
    source_id = vault.encrypt(request.db_url.encode()).decode()
    try:
        async with asyncio.timeout(config.CONNECT_DEADLINE_SECONDS):
            source = await get_source(source_id)
        log.info("connect ok tables=%d", len(source.tables))
    except TimeoutError:
        log.warning("connect is slow, still loading")  # /chat will wait for the same task
    except Exception as error:
        log.error("connect failed error=%s", type(error).__name__)
        raise HTTPException(400, "could not read that database") from None
    return {"source_id": source_id}


@app.post("/chat")
async def chat(request: ChatRequest) -> dict:
    started = time.monotonic()
    reply, outcome = Reply(HANDOFF_TEXT, True), "ok"
    try:
        async with asyncio.timeout(config.CHAT_DEADLINE_SECONDS):
            session = get_session(request.source_id, request.session_id)
            async with session.lock:  # one conversation is answered strictly in order
                source = await get_source(request.source_id)
                try:
                    reply = await answer(llm, source.db, source.card, source.tables,
                                         list(session.history), request.message)
                finally:
                    session.history += [{"role": "user", "content": request.message},
                                        {"role": "assistant", "content": reply.answer}]
                    del session.history[:-2 * config.HISTORY_TURNS]
    except Exception as error:  # any failure becomes a polite handoff, never a 500
        outcome = type(error).__name__
    log.info("chat outcome=%s handoff=%s seconds=%.1f", outcome, reply.handoff, time.monotonic() - started)
    return {"answer": reply.answer, "handoff": reply.handoff}
