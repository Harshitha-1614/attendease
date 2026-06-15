# AttendEase — Employee Attendance Management System

A full-stack web application for tracking employee attendance, monitoring
working hours, managing leave requests, and analyzing attendance behavior.
The system includes a machine learning module that classifies employees
into attendance behavior categories, and a generative AI module that
writes plain-language HR insight reports.

---

## Features

### Employee Portal
- Register and log in with a personal account
- Daily check-in / check-out with automatic late detection (after 9:30 AM)
- Personal dashboard with monthly attendance percentage, late count,
  absences, and recent activity
- Full attendance history with month filter
- Apply for leave (casual, sick, earned, work from home, unpaid) and
  track request status

### HR / Admin Portal
- Organization-wide overview: present/absent/late counts, weekly trend,
  department snapshot
- Employee directory with today's attendance status
- Attendance records table with month and department filters, plus a
  manual mark/edit tool for corrections
- Leave request review (approve / reject)
- Per-employee attendance report with:
  - **Behavior prediction** — Regular / At-Risk / Irregular classification
    with confidence breakdown
  - **AI-generated insight report** — a written summary and recommendations
    based on the employee's recent attendance pattern

---

## Tech Stack

| Layer            | Technology                              |
|------------------|------------------------------------------|
| Frontend         | HTML, CSS, JavaScript (Jinja templates)   |
| Backend          | Flask (Python)                            |
| Database         | SQLite                                    |
| Prediction model | scikit-learn — Random Forest Classifier   |
| Insight reports  | Claude API (Anthropic)                    |

---

## Project Structure

```
attendance_system/
├── app.py                     # Main Flask application
├── train_model.py             # Builds the dataset and trains the prediction model
├── requirements.txt
├── data/
│   └── attendance_dataset.csv # Training dataset
├── models/
│   ├── rf_model.pkl           # Trained Random Forest model
│   ├── label_encoder.pkl      # Category label encoder
│   └── features.pkl           # Feature column order
├── templates/                 # HTML pages
├── static/
│   └── css/main.css           # Stylesheet
└── attendance.db              # SQLite database (created on first run)
```

---

## Setup & Run

1. **Install dependencies**

   ```bash
   pip install -r requirements.txt
   ```

2. **(Optional) Retrain the prediction model**

   A trained model is already included in `models/`. To rebuild it from
   scratch:

   ```bash
   python train_model.py
   ```

   This generates `data/attendance_dataset.csv`, trains the classifier,
   prints accuracy and a confusion matrix, and saves the model files.

3. **Set your Claude API key (for AI insight reports)**

   The insight report feature calls the Anthropic API. Set your key as an
   environment variable before starting the server:

   ```bash
   export ANTHROPIC_API_KEY=your_key_here     # macOS / Linux
   set ANTHROPIC_API_KEY=your_key_here        # Windows
   ```

   If no key is set, every other feature still works — only the "Generate
   Report" button on the employee report page will show an error message.

4. **Run the application**

   ```bash
   python app.py
   ```

   Open `http://127.0.0.1:5000` in your browser.

---

## Demo Accounts

The database is seeded automatically on first run with one HR admin and
seven sample employees (with 60 days of sample attendance history each).

| Role     | Email                       | Password |
|----------|------------------------------|----------|
| HR Admin | admin@attendease.com         | admin123 |
| Employee | james.k@attendease.com       | pass123  |
| Employee | priya.n@attendease.com       | pass123  |
| Employee | marcus.t@attendease.com      | pass123  |

You can also register a new employee account from the login page.

---

## How the Behavior Prediction Works

For each employee, the system looks at their last 30 working days and
calculates:

- Total working days and days present
- Number of absences and late arrivals
- Average working hours per day
- Monday and Friday attendance rates
- Leave frequency
- Current consecutive attendance streak
- Overall attendance percentage

These ten values are passed to a Random Forest Classifier trained on a
labeled dataset of 800 employee attendance profiles. The model outputs one
of three categories — **Regular Attendee**, **At-Risk Employee**, or
**Irregular Attendance Pattern** — along with a confidence score for each
category. The trained model reaches about 99% accuracy on the held-out
test set (see `train_model.py` output).

---

## How the Insight Report Works

When an HR admin clicks "Generate Report" on an employee's page, the
backend packages that employee's 30-day attendance statistics and behavior
classification into a prompt, sends it to the Claude API, and displays the
returned summary directly in the dashboard — written in plain, professional
HR language with no technical terms.

---

## Notes

- Attendance is automatically marked **Late** if an employee checks in
  after 9:30 AM, and **Present** otherwise.
- The database file `attendance.db` is created automatically the first
  time the app runs. Delete it and restart the app to reset all data.
- This project was built as a learning exercise to practice full-stack
  development, data preprocessing, classification models, and integrating
  a language model API into a real application.
