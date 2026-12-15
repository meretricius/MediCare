-- MediCare: MySQL script (database, tables, sample data)
-- Run in MySQL Workbench: File > Open SQL Script, then Execute (lightning icon).

CREATE DATABASE IF NOT EXISTS medicare CHARACTER SET utf8mb4;
USE medicare;

CREATE TABLE IF NOT EXISTS patients (
  id            INT AUTO_INCREMENT PRIMARY KEY,
  full_name     VARCHAR(100) NOT NULL,
  email         VARCHAR(120) NOT NULL UNIQUE,
  phone         VARCHAR(30)  NOT NULL,
  password_hash VARCHAR(255) NOT NULL,
  created_at    TIMESTAMP DEFAULT CURRENT_TIMESTAMP
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS doctors (
  id            INT AUTO_INCREMENT PRIMARY KEY,
  name          VARCHAR(100) NOT NULL,
  specialty     VARCHAR(30)  NOT NULL,
  rating        DECIMAL(2,1) NOT NULL DEFAULT 4.5,
  experience    INT NOT NULL DEFAULT 1,
  work_days     VARCHAR(7) NOT NULL DEFAULT '123456'
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS appointments (
  id         INT AUTO_INCREMENT PRIMARY KEY,
  patient_id INT NOT NULL,
  doctor_id  INT NOT NULL,
  appt_date  DATE NOT NULL,
  appt_time  VARCHAR(5) NOT NULL,
  reason     VARCHAR(255) NOT NULL DEFAULT '',
  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  UNIQUE (doctor_id, appt_date, appt_time),
  FOREIGN KEY (patient_id) REFERENCES patients(id) ON DELETE CASCADE,
  FOREIGN KEY (doctor_id)  REFERENCES doctors(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS medicines (
  id       INT AUTO_INCREMENT PRIMARY KEY,
  name     VARCHAR(100) NOT NULL,
  category VARCHAR(20)  NOT NULL,
  price    INT NOT NULL,
  stock    INT NOT NULL DEFAULT 0
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS orders (
  id         INT AUTO_INCREMENT PRIMARY KEY,
  patient_id INT NOT NULL,
  total      INT NOT NULL,
  address    VARCHAR(255) NOT NULL,
  status     VARCHAR(12) NOT NULL DEFAULT 'placed',
  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  FOREIGN KEY (patient_id) REFERENCES patients(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS order_items (
  id          INT AUTO_INCREMENT PRIMARY KEY,
  order_id    INT NOT NULL,
  medicine_id INT NOT NULL,
  qty         INT NOT NULL,
  price       INT NOT NULL,
  FOREIGN KEY (order_id)    REFERENCES orders(id) ON DELETE CASCADE,
  FOREIGN KEY (medicine_id) REFERENCES medicines(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS symptom_logs (
  id         INT AUTO_INCREMENT PRIMARY KEY,
  patient_id INT NOT NULL,
  symptom    VARCHAR(30) NOT NULL,
  severity   INT NOT NULL,
  logged_on  DATE NOT NULL,
  notes      VARCHAR(255) NOT NULL DEFAULT '',
  FOREIGN KEY (patient_id) REFERENCES patients(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- Sample doctors
INSERT INTO doctors (name, specialty, rating, experience, work_days) VALUES ('Dr. Aziz Karimov', 'general', 4.8, 12, '12345');
INSERT INTO doctors (name, specialty, rating, experience, work_days) VALUES ('Dr. Dilnoza Rakhimova', 'cardiology', 4.9, 15, '135');
INSERT INTO doctors (name, specialty, rating, experience, work_days) VALUES ('Dr. Sardor Yusupov', 'dermatology', 4.7, 8, '246');
INSERT INTO doctors (name, specialty, rating, experience, work_days) VALUES ('Dr. Malika Tursunova', 'pediatrics', 4.9, 10, '123456');
INSERT INTO doctors (name, specialty, rating, experience, work_days) VALUES ('Dr. Jasur Ibragimov', 'neurology', 4.6, 14, '1245');
INSERT INTO doctors (name, specialty, rating, experience, work_days) VALUES ('Dr. Nodira Saidova', 'ent', 4.5, 7, '3456');
INSERT INTO doctors (name, specialty, rating, experience, work_days) VALUES ('Dr. Bekzod Alimov', 'dentistry', 4.7, 9, '12345');
INSERT INTO doctors (name, specialty, rating, experience, work_days) VALUES ('Dr. Gulnora Hasanova', 'orthopedics', 4.4, 11, '2346');

-- Sample medicines
INSERT INTO medicines (name, category, price, stock) VALUES ('Paracetamol 500 mg', 'pain', 6000, 120);
INSERT INTO medicines (name, category, price, stock) VALUES ('Ibuprofen 200 mg', 'pain', 14000, 80);
INSERT INTO medicines (name, category, price, stock) VALUES ('Diclofenac gel 30 g', 'pain', 22000, 40);
INSERT INTO medicines (name, category, price, stock) VALUES ('No-Spa 40 mg', 'pain', 25000, 60);
INSERT INTO medicines (name, category, price, stock) VALUES ('Saline nasal spray', 'cold', 18000, 70);
INSERT INTO medicines (name, category, price, stock) VALUES ('Throat lozenges', 'cold', 15000, 90);
INSERT INTO medicines (name, category, price, stock) VALUES ('Cough syrup 100 ml', 'cold', 28000, 50);
INSERT INTO medicines (name, category, price, stock) VALUES ('Antiviral tablets', 'cold', 45000, 35);
INSERT INTO medicines (name, category, price, stock) VALUES ('Vitamin C 1000 mg', 'vitamins', 35000, 60);
INSERT INTO medicines (name, category, price, stock) VALUES ('Vitamin D3 2000 IU', 'vitamins', 48000, 45);
INSERT INTO medicines (name, category, price, stock) VALUES ('Multivitamin 60 tabs', 'vitamins', 85000, 30);
INSERT INTO medicines (name, category, price, stock) VALUES ('Omega-3 capsules', 'vitamins', 90000, 25);
INSERT INTO medicines (name, category, price, stock) VALUES ('Moisturizing cream', 'skin', 45000, 40);
INSERT INTO medicines (name, category, price, stock) VALUES ('Sunscreen SPF 50', 'skin', 70000, 30);
INSERT INTO medicines (name, category, price, stock) VALUES ('Antiseptic cream', 'skin', 16000, 55);
INSERT INTO medicines (name, category, price, stock) VALUES ('Activated charcoal', 'stomach', 7000, 100);
INSERT INTO medicines (name, category, price, stock) VALUES ('Probiotic 20 caps', 'stomach', 65000, 35);
INSERT INTO medicines (name, category, price, stock) VALUES ('Antacid chewables', 'stomach', 18000, 60);
INSERT INTO medicines (name, category, price, stock) VALUES ('Oral rehydration salts', 'stomach', 9000, 80);
INSERT INTO medicines (name, category, price, stock) VALUES ('Bandage roll', 'firstaid', 5000, 100);
INSERT INTO medicines (name, category, price, stock) VALUES ('Antiseptic solution', 'firstaid', 12000, 70);
INSERT INTO medicines (name, category, price, stock) VALUES ('Adhesive plasters', 'firstaid', 8000, 90);
INSERT INTO medicines (name, category, price, stock) VALUES ('Digital thermometer', 'firstaid', 55000, 20);
INSERT INTO medicines (name, category, price, stock) VALUES ('Baby paracetamol syrup', 'baby', 24000, 40);
INSERT INTO medicines (name, category, price, stock) VALUES ('Diaper rash cream', 'baby', 32000, 35);
INSERT INTO medicines (name, category, price, stock) VALUES ('Baby saline drops', 'baby', 20000, 45);

-- Example queries used in the demonstration
SELECT * FROM doctors;
SELECT * FROM medicines WHERE category = 'pain';
SELECT a.id, p.full_name, d.name AS doctor, a.appt_date, a.appt_time FROM appointments a JOIN patients p ON p.id = a.patient_id JOIN doctors d ON d.id = a.doctor_id ORDER BY a.appt_date, a.appt_time;
