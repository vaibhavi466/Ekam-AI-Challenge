-- Test database for an unseen business: a small pharmacy chain.
-- Deliberately awkward: CamelCase names, no declared foreign keys, prices in paise, stock by batch
-- with expiry dates, Y/N flags, brand and generic names, a view, and an empty table.
CREATE TABLE "Medicine" ("MedId" int PRIMARY KEY, "BrandName" text, "GenericName" text, "Strength" text,
  "Form" text, "PackSize" int, "MrpPaise" int, "DiscPct" int, "RxRequired" char(1), "Discontinued" char(1));
COMMENT ON COLUMN "Medicine"."MrpPaise" IS 'Maximum retail price of one pack, in paise (100 paise = 1 rupee)';
COMMENT ON COLUMN "Medicine"."DiscPct" IS 'Percent off MRP charged at the counter';
INSERT INTO "Medicine" VALUES
 (1,'Dolofix','Paracetamol','650 mg','Tablet',15,3000,10,'N','N'),
 (2,'Dolofix','Paracetamol','500 mg','Tablet',10,1500,0,'N','N'),
 (3,'Febrinil Syrup','Paracetamol','250 mg/5 ml','Syrup',1,6000,5,'N','N'),
 (4,'Azivra','Azithromycin','500 mg','Tablet',3,12000,0,'Y','N'),
 (5,'Glucomet','Metformin','500 mg','Tablet',20,4000,15,'Y','N'),
 (6,'Glucomet','Metformin','1000 mg','Tablet',20,7000,15,'Y','N'),
 (7,'Allerzin','Cetirizine','10 mg','Tablet',10,2000,0,'N','N'),
 (8,'Coldnil','Phenylephrine + Paracetamol','standard','Tablet',10,4500,0,'N','Y'),
 (9,'Vitarise C','Vitamin C','1000 mg','Effervescent tablet',20,38000,20,'N','N'),
 (10,'Acidease','Pantoprazole','40 mg','Tablet',15,14000,10,'Y','N');
CREATE TABLE "Branch" ("BrCode" text PRIMARY KEY, "Area" text, "City" text, "OpenHrs" text, "HomeDelivery" char(1), "Phone" text);
INSERT INTO "Branch" VALUES
 ('KP','Koregaon Park','Pune','08:00-23:00','Y','020-5550101'),
 ('AU','Aundh','Pune','24x7','Y','020-5550102'),
 ('CG','C-Scheme','Jaipur','09:00-21:30','N','0141-5550103');
CREATE TABLE "StockBatch" ("BatchNo" text PRIMARY KEY, "MedId" int, "BrCode" text, "Packs" int, "ExpiresOn" date);
COMMENT ON TABLE "StockBatch" IS 'Packs on hand by batch. Batches past ExpiresOn cannot be sold.';
INSERT INTO "StockBatch" VALUES
 ('B01',1,'KP',40,'2027-09-30'),('B02',1,'AU',25,'2027-06-30'),('B03',1,'KP',12,'2026-10-31'),
 ('B04',2,'CG',30,'2027-12-31'),('B05',3,'AU',6,'2026-11-30'),('B06',3,'KP',9,'2027-03-31'),
 ('B07',4,'AU',18,'2027-08-31'),('B08',5,'KP',22,'2028-01-31'),('B09',5,'CG',14,'2027-05-31'),
 ('B10',6,'AU',0,'2027-05-31'),('B11',7,'CG',50,'2028-02-28'),('B12',7,'KP',5,'2027-01-31'),
 ('B13',9,'AU',11,'2027-07-31'),('B14',10,'CG',8,'2026-12-01'),('B15',10,'KP',16,'2027-10-31');
CREATE TABLE "Patient" ("PatId" int PRIMARY KEY, "FullName" text, "MobileNo" text, "Dob" date);
INSERT INTO "Patient" VALUES (1,'Rohan Kale','9800000001','1980-02-11'),(2,'Sara Khan','9800000002','1992-07-23');
CREATE TABLE "SaleHdr" ("BillNo" text PRIMARY KEY, "PatId" int, "BrCode" text, "BillDate" date, "Mode" text, "DlvStatus" text);
INSERT INTO "SaleHdr" VALUES
 ('PH-9001',1,'KP','2026-12-26','home delivery','out_for_delivery'),
 ('PH-9002',2,'AU','2026-12-10','counter','collected'),
 ('PH-9003',2,'KP','2026-12-24','home delivery','delivered');
CREATE TABLE "SaleLine" ("BillNo" text, "MedId" int, "Qty" int, "LineTotalPaise" int);
INSERT INTO "SaleLine" VALUES ('PH-9001',1,2,5400),('PH-9001',9,1,30400),('PH-9002',4,1,12000),('PH-9003',5,3,10200);
CREATE TABLE "Notice" ("Code" text PRIMARY KEY, "Body" text);
INSERT INTO "Notice" VALUES
 ('RX','Prescription medicines are sold only against a valid prescription, not older than 6 months.'),
 ('RET','Unopened packs can be returned within 7 days of the bill date with the bill. Syrups cannot be returned.'),
 ('DLV','Home delivery is free on bills of Rs 300 or more, otherwise Rs 40. Orders placed before 6 PM are delivered the same day.');
CREATE TABLE "Offer" ("OfferId" int PRIMARY KEY, "Title" text, "ValidTill" date);
CREATE VIEW "SellableStock" AS SELECT "MedId", "BrCode", sum("Packs") AS "Packs" FROM "StockBatch"
  WHERE "ExpiresOn" >= CURRENT_DATE GROUP BY 1, 2;
