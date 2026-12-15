-- MediCare database schema (MySQL 8 / MariaDB)
-- Created automatically on first start by db.init_db(). You can also run it by hand.
-- Create the database first with:  CREATE DATABASE medicare CHARACTER SET utf8mb4
-- Upgrading from version 1? Run  DROP DATABASE medicare  once, then start the app again.

CREATE TABLE IF NOT EXISTS patients (
  id            INT AUTO_INCREMENT PRIMARY KEY,
  full_name     VARCHAR(100) NOT NULL,
  email         VARCHAR(120) NOT NULL UNIQUE,
  phone         VARCHAR(30)  NOT NULL,
  password_hash VARCHAR(255) NOT NULL,
  created_at    TIMESTAMP DEFAULT CURRENT_TIMESTAMP
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- work_days: ISO weekday digits the doctor works, 1 = Monday ... 7 = Sunday (e.g. 12345)
CREATE TABLE IF NOT EXISTS doctors (
  id            INT AUTO_INCREMENT PRIMARY KEY,
  name          VARCHAR(100) NOT NULL,
  specialty     VARCHAR(30)  NOT NULL,
  rating        DECIMAL(2,1) NOT NULL DEFAULT 4.5,
  experience    INT NOT NULL DEFAULT 1,
  work_days     VARCHAR(7) NOT NULL DEFAULT '123456'
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- One doctor cannot have two patients at the same date and time (UNIQUE below).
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

-- status: placed or cancelled.  Item price is copied so old orders keep their price.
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

-- severity 1 (mild) to 5 (very severe)
CREATE TABLE IF NOT EXISTS symptom_logs (
  id         INT AUTO_INCREMENT PRIMARY KEY,
  patient_id INT NOT NULL,
  symptom    VARCHAR(30) NOT NULL,
  severity   INT NOT NULL,
  logged_on  DATE NOT NULL,
  notes      VARCHAR(255) NOT NULL DEFAULT '',
  FOREIGN KEY (patient_id) REFERENCES patients(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
