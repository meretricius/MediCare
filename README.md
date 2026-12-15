# Medicare_SynergyTeam
MediCare — Clinic Appointment System | System Analysis and Design | Mini Project 2 | Synergy Team

## Project Overview

MediCare is a database-driven healthcare desktop application designed to simplify patient appointment booking, medicine ordering, and personal symptom tracking.

The project addresses common problems in traditional healthcare services, including manual appointment scheduling, long waiting times, double booking, and limited access to doctor availability.

MediCare combines a user-friendly interface with a Python backend and a relational MySQL database.

## Main Features

- Patient registration and authentication
- Doctor directory with 8 medical specializations
- Appointment booking, rescheduling, and cancellation
- Real-time appointment slot availability
- Double-booking prevention
- Online pharmacy with 26 medicines across 7 categories
- Shopping cart and order management
- Symptom tracking and severity monitoring
- Personal health index and activity dashboard
- Appointment calendar and calendar export
- Global search functionality
- Light and dark interface modes
- Multilingual support: English, Russian, and Uzbek

## Technology Stack

| Technology | Purpose |
|---|---|
| Python 3 | Application development |
| Flask | Backend framework |
| MySQL | Relational database management |
| PyMySQL | Python–MySQL connection |
| HTML5 | User interface structure |
| CSS3 | Interface styling |
| JavaScript | Interactive functionality |
| pytest | Automated system testing |

## System Architecture

The application consists of four interconnected layers:

1. **Presentation Layer** — HTML, CSS, and JavaScript displayed in a standalone desktop window.
2. **Application Layer** — Flask routes, authentication, sessions, and request processing.
3. **Business Logic Layer** — Appointment validation, pharmacy orders, symptom tracking, and database transactions.
4. **Database Layer** — MySQL database connected through PyMySQL.

## Database Design

The implemented MySQL database consists of seven relational tables:

| Table | Description |
|---|---|
| patients | Patient accounts and personal information |
| doctors | Doctor profiles, specialties, and working schedules |
| appointments | Patient appointment records |
| medicines | Medicine catalogue, prices, and stock |
| orders | Patient pharmacy orders |
| order_items | Individual products within orders |
| symptom_logs | Patient symptom tracking records |

The database uses primary keys, foreign keys, unique constraints, and transactions to maintain data integrity and prevent duplicate appointments.

## System Analysis and Design

The project documentation includes:

- Functional requirements and stakeholder analysis
- Use Case Diagrams
- Business Process Modeling (BPM)
- Conceptual Entity-Relationship Diagrams (Chen ERD)
- Relational Entity-Relationship Diagrams (IE ERD)
- Database design and relationships
- Proposed clinical workflows

The initial system design covers patient booking, reception check-in, doctor consultations, and administrative reporting. The current implementation focuses on patient-facing appointment booking, pharmacy services, and symptom tracking.

## Repository Structure

| Directory | Contents |
|---|---|
| database/ | MySQL database scripts |
| medicare_source/ | Python source code, interface files, dependencies, and automated tests |
| report_presentation/ | Final project report and presentation |
| README.md | Project overview and installation instructions |

## Installation and Setup

### Prerequisites

- Python 3
- MySQL Server
- MySQL Workbench (recommended)
- Windows operating system for the desktop launcher

### Running the Application

1. Download or clone this repository.
2. Open the `medicare_source` folder.
3. Make sure MySQL Server is installed and running.
4. Run `Setup.bat` to install the required dependencies.
5. Launch the application using `MediCare.bat` or the MediCare desktop shortcut.
6. Enter your local MySQL password when prompted.
7. Register a patient account and start using the application.

The application initializes the required database tables and sample data on startup when the database is empty. SQL scripts are also provided for database inspection and manual setup.

For additional configuration and command-line instructions, refer to the README file inside the `medicare_source` directory.

## Security and Testing

The application includes:

- Password hashing
- CSRF protection
- Patient-specific data access
- Input validation
- Double-booking prevention
- Transaction rollback
- Automated testing with pytest

The project presentation reports 56 passing automated tests covering application functionality and reliability.

## Future Improvements

- Doctor consultation management
- Receptionist and administrator dashboards
- Appointment reminders
- Online payment integration
- Clinic location and map integration
- Advanced reporting and analytics

## Team Members

**Synergy Team**

| Team Member | Group |
|---|---|
| Amira Aminova | Project Leader ID: 202690169, Group I25C |
| Madina Aburuykulova  | ID: 202590152, Group I25B |
| Jasmina Nizamatdinova | ID: 202590464, Group I25D |
| Charos Choriyeva | ID: 202590170, Group I25B |
