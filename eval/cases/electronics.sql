-- Test database for an unseen business: an electronics retailer with repair centres.
-- Deliberately awkward: abbreviated names, a price list with start dates, numeric status codes in a
-- lookup table, specifications stored as name/value rows, and policies split across tables.
CREATE TABLE brand_mst (brand_cd text PRIMARY KEY, brand_nm text, wty_months int);
INSERT INTO brand_mst VALUES ('NVA','Novaro',12),('ZEN','Zentrix',24),('KLP','Kalpa',12);
CREATE TABLE cat_mst (cat_cd text PRIMARY KEY, cat_desc text, return_days int);
COMMENT ON COLUMN cat_mst.return_days IS 'Days after delivery in which an item can be returned. 0 means not returnable.';
INSERT INTO cat_mst VALUES ('PHN','Smartphone',7),('LAP','Laptop',7),('TV','Television',10),('EAR','Earbuds and headphones',0),('ACC','Accessory',15);
CREATE TABLE itm_mst (itm_id int PRIMARY KEY, itm_nm text, brand_cd text REFERENCES brand_mst, cat_cd text REFERENCES cat_mst, itm_sts int);
COMMENT ON COLUMN itm_mst.itm_sts IS '1 = on sale, 2 = coming soon, 9 = discontinued';
INSERT INTO itm_mst VALUES
 (1,'Novaro Pulse 8 (128 GB)','NVA','PHN',1),(2,'Novaro Pulse 8 (256 GB)','NVA','PHN',1),(3,'Novaro Pulse 7 (128 GB)','NVA','PHN',9),
 (4,'Kalpa One Lite (64 GB)','KLP','PHN',1),(5,'Zentrix Book 14','ZEN','LAP',1),(6,'Zentrix Book 16 Pro','ZEN','LAP',1),
 (7,'Kalpa Vision 43','KLP','TV',1),(8,'Kalpa Vision 55','KLP','TV',1),(9,'Novaro Buds Air','NVA','EAR',1),
 (10,'Zentrix 65W Charger','ZEN','ACC',1),(11,'Novaro Pulse 9 (256 GB)','NVA','PHN',2);
CREATE TABLE itm_price (itm_id int REFERENCES itm_mst, eff_from date, price numeric(10,2), PRIMARY KEY (itm_id, eff_from));
COMMENT ON TABLE itm_price IS 'Price list. The price in force is the row with the latest eff_from that is not in the future.';
INSERT INTO itm_price VALUES
 (1,'2026-06-01',24999),(1,'2026-12-01',22999),(1,'2027-01-15',21499),(2,'2026-06-01',27999),(2,'2026-12-01',25999),
 (3,'2025-06-01',18999),(4,'2026-03-01',9499),(5,'2026-04-01',58990),(5,'2026-11-15',54990),(6,'2026-04-01',92500),
 (7,'2026-02-01',27990),(7,'2027-01-10',25990),(8,'2026-02-01',42990),(8,'2026-10-01',39990),(9,'2026-05-01',3499),(10,'2026-05-01',2299);
CREATE TABLE itm_spec (itm_id int REFERENCES itm_mst, spec_nm text, spec_val text, PRIMARY KEY (itm_id, spec_nm));
INSERT INTO itm_spec VALUES
 (1,'RAM','8 GB'),(1,'Battery','5000 mAh'),(1,'5G','Yes'),(1,'Colours','Black, Mint'),(2,'RAM','12 GB'),(2,'Battery','5000 mAh'),(2,'5G','Yes'),(2,'Colours','Black'),
 (4,'RAM','4 GB'),(4,'Battery','6000 mAh'),(4,'5G','No'),(4,'Colours','Blue, Grey'),
 (5,'RAM','16 GB'),(5,'Storage','512 GB SSD'),(5,'Weight','1.38 kg'),(6,'RAM','32 GB'),(6,'Storage','1 TB SSD'),(6,'Weight','1.95 kg'),
 (7,'Screen','43 inch'),(7,'Resolution','4K'),(8,'Screen','55 inch'),(8,'Resolution','4K'),(9,'Battery','30 hours with case'),(9,'Noise cancellation','Yes'),(10,'Ports','2 USB-C');
CREATE TABLE outlet (outlet_cd text PRIMARY KEY, outlet_nm text, city text, opens time, closes time, weekly_off text, has_service_centre boolean);
INSERT INTO outlet VALUES ('LKO1','Hazratganj','Lucknow','10:30','21:00','None',true),('LKO2','Gomti Nagar','Lucknow','11:00','21:30','Tuesday',false),
 ('IND1','Vijay Nagar','Indore','10:00','20:30','Monday',true),('SRT1','Adajan','Surat','10:30','21:00','None',false);
CREATE TABLE outlet_stk (outlet_cd text REFERENCES outlet, itm_id int REFERENCES itm_mst, on_hand int, reserved int, PRIMARY KEY (outlet_cd, itm_id));
COMMENT ON COLUMN outlet_stk.reserved IS 'Units already promised to other customers. Units free to sell = on_hand - reserved.';
INSERT INTO outlet_stk VALUES ('LKO1',1,6,2),('LKO1',2,1,1),('LKO1',5,3,0),('LKO1',8,2,1),('LKO1',9,20,0),('LKO2',1,0,0),('LKO2',4,9,1),('LKO2',7,4,0),
 ('IND1',1,3,3),('IND1',2,5,1),('IND1',6,2,0),('IND1',9,0,0),('SRT1',4,7,0),('SRT1',5,1,0),('SRT1',8,5,2),('SRT1',10,12,0);
CREATE TABLE sts_lkp (sts_cd int PRIMARY KEY, sts_desc text);
INSERT INTO sts_lkp VALUES (10,'Placed'),(20,'Packed'),(30,'Shipped'),(40,'Delivered'),(90,'Cancelled');
CREATE TABLE ord_hdr (ord_no text PRIMARY KEY, cust_nm text, cust_mobile text, ord_dt date, sts_cd int REFERENCES sts_lkp, ship_dt date, dlv_dt date, eta_dt date, courier text);
INSERT INTO ord_hdr VALUES
 ('VE-7001','Imran Sheikh','9811100001','2026-12-22',30,'2026-12-24',NULL,'2026-12-29','BlueDart'),
 ('VE-7002','Pooja Nair','9811100002','2026-12-15',40,'2026-12-16','2026-12-19','2026-12-19','Delhivery'),
 ('VE-7003','Tarun Bedi','9811100003','2026-12-20',40,'2026-12-21','2026-12-23','2026-12-24','BlueDart'),
 ('VE-7004','Leela Rao','9811100004','2026-12-26',10,NULL,NULL,'2027-01-02',NULL);
CREATE TABLE ord_ln (ord_no text REFERENCES ord_hdr, ln int, itm_id int REFERENCES itm_mst, qty int, unit_price numeric(10,2), PRIMARY KEY (ord_no, ln));
INSERT INTO ord_ln VALUES ('VE-7001',1,5,1,54990),('VE-7001',2,10,1,2299),('VE-7002',1,1,1,22999),('VE-7003',1,8,1,39990),('VE-7003',2,9,2,3499),('VE-7004',1,4,2,9499);
CREATE TABLE coupon (code text PRIMARY KEY, pct_off int, max_off int, min_cart int, valid_from date, valid_to date, cat_cd text REFERENCES cat_mst);
COMMENT ON COLUMN coupon.cat_cd IS 'Only for this category. NULL = all categories.';
INSERT INTO coupon VALUES ('YEAREND10',10,2000,10000,'2026-12-20','2026-12-31',NULL),('DIWALI15',15,5000,20000,'2026-11-01','2026-11-15',NULL),('LAPTOP5',5,3000,50000,'2026-12-01','2027-01-31','LAP');
CREATE TABLE repair_job (job_no text PRIMARY KEY, outlet_cd text REFERENCES outlet, itm_id int REFERENCES itm_mst, received_on date, fault text, est_cost numeric(10,2), ready_on date, state text);
INSERT INTO repair_job VALUES ('RJ-310','LKO1',1,'2026-12-18','Cracked screen',6500,'2026-12-30','Waiting for part'),('RJ-311','IND1',5,'2026-12-10','Keyboard not working',0,'2026-12-20','Ready for pickup');
CREATE TABLE store_rule (rule_key text PRIMARY KEY, rule_text text);
INSERT INTO store_rule VALUES ('cancel','An order can be cancelled free of charge until it is shipped. A shipped order cannot be cancelled.'),
 ('shipping','Shipping is free on orders of Rs 5,000 or more. Smaller orders pay Rs 99.'),
 ('warranty','Warranty length depends on the brand and starts on the delivery date. Physical damage and liquid damage are not covered.'),
 ('emi','No-cost EMI for 6 months is available on items priced Rs 15,000 or more, on credit cards only.');
GRANT SELECT ON ALL TABLES IN SCHEMA public TO ekam_reader;
