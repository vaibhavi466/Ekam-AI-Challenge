-- Test database: a hotel group with short column names, no foreign keys and its own schema.
CREATE SCHEMA pms;
SET search_path = pms;
CREATE TABLE prop(pid int, nm text, cty text, star int, chkin time, chkout time, pool boolean, pet_ok boolean, ph text);
INSERT INTO prop VALUES
 (1,'Sagar Bay Resort','Goa',5,'14:00','11:00',true,true,'0832-555-0101'),
 (2,'Sagar City Inn','Kochi',3,'13:00','10:00',false,false,'0484-555-0102'),
 (3,'Sagar Hill Retreat','Munnar',4,'14:00','11:00',true,false,'04865-555-0103');
CREATE TABLE rm_typ(rt_id int, prop_id int, descr text, bed text, max_occ int, rate numeric(9,2), tax_pct numeric(4,1), act char(1));
INSERT INTO rm_typ VALUES
 (11,1,'Garden Room','Twin',2,6500.00,12.0,'Y'),(12,1,'Sea View Deluxe','King',3,9800.00,18.0,'Y'),
 (13,1,'Beach Villa','King',4,18500.00,18.0,'Y'),(14,1,'Old Wing Single','Single',1,2900.00,12.0,'N'),
 (21,2,'Standard Double','Queen',2,3200.00,12.0,'Y'),(22,2,'Business Suite','King',3,5400.50,12.0,'Y'),
 (31,3,'Valley Room','Queen',2,5200.00,12.0,'Y'),(32,3,'Tea Garden Cottage','King',4,8900.00,18.0,'Y');
CREATE TABLE rm(rm_no text, prop_id int, rt_id int, flr int, st text);
INSERT INTO rm VALUES
 ('101',1,11,1,'VAC'),('102',1,11,1,'OCC'),('103',1,11,1,'VAC'),('201',1,12,2,'OCC'),('202',1,12,2,'OCC'),
 ('V1',1,13,0,'VAC'),('V2',1,13,0,'OOO'),('11',2,21,1,'VAC'),('12',2,21,1,'VAC'),('13',2,21,1,'OCC'),('14',2,21,1,'VAC'),
 ('31',2,22,3,'VAC'),('1',3,31,1,'OCC'),('2',3,31,1,'VAC'),('C1',3,32,0,'VAC'),('C2',3,32,0,'VAC');
CREATE TABLE gst(gid int, fnm text, lnm text, eml text, cell text);
INSERT INTO gst VALUES (501,'Asha','Pillai','asha@example.com','9000000001'),(502,'Imran','Qureshi','imran@example.com','9000000002'),
 (503,'Leela','Thomas','leela@example.com','9000000003');
CREATE TABLE bkg(bk_ref text, gid int, prop_id int, rt_id int, ci date, co date, st text, tot numeric(10,2), paid numeric(10,2), made_on date);
INSERT INTO bkg VALUES
 ('HB1001',501,1,12,'2027-01-10','2027-01-13','CNF',34692.00,10000.00,'2026-12-01'),
 ('HB1002',502,2,21,'2026-12-05','2026-12-07','CHK',7168.00,7168.00,'2026-11-20'),
 ('HB1003',503,3,32,'2027-02-01','2027-02-03','CAN',21004.00,0.00,'2026-12-10'),
 ('HB1004',502,3,31,'2027-01-20','2027-01-22','CNF',11648.00,11648.00,'2026-12-18');
CREATE TABLE faq(id int, q text, a text);
INSERT INTO faq VALUES
 (1,'Cancellation','Free cancellation up to 7 days before check-in. Later cancellations are charged one night.'),
 (2,'Breakfast','Breakfast is included for Sea View Deluxe, Beach Villa and Tea Garden Cottage. For other rooms it costs Rs 450 per person per day.'),
 (3,'Extra bed','An extra bed costs Rs 1,200 per night and is possible only in rooms for 3 or more guests.'),
 (4,'Early check-in','Early check-in from 9 AM costs Rs 1,000, subject to availability.'),
 (5,'Pets','Pets are welcome only at properties marked pet friendly, at Rs 800 per stay.');
