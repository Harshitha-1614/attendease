from flask import Flask, render_template, request, jsonify, redirect, url_for, session, flash
import sqlite3
import hashlib
import os
import json
from datetime import datetime, date, timedelta
import joblib
import numpy as np
import pandas as pd
import requests
import random

_tmpl = os.environ.get('FLASK_TEMPLATE_FOLDER',
              os.path.join(os.path.dirname(os.path.abspath(__file__)), 'templates'))
_static = os.environ.get('FLASK_STATIC_FOLDER',
              os.path.join(os.path.dirname(os.path.abspath(__file__)), 'static'))
app = Flask(__name__, template_folder=_tmpl, static_folder=_static)
app.secret_key = 'attendease_secret_2024_hrms'

@app.template_filter('day_name')
def day_name_filter(date_str):
    try:
        return datetime.strptime(date_str, '%Y-%m-%d').strftime('%A')
    except:
        return ''

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
# Netlify filesystem is read-only except /tmp
_is_netlify = os.environ.get('NETLIFY') == 'true' or os.environ.get('AWS_LAMBDA_FUNCTION_NAME') is not None
DB_PATH = '/tmp/attendance.db' if _is_netlify else os.path.join(BASE_DIR, 'attendance.db')

# Load ML model
try:
    clf = joblib.load(os.path.join(BASE_DIR, 'models', 'rf_model.pkl'))  # BASE_DIR resolves correctly
    le = joblib.load(os.path.join(BASE_DIR, 'models', 'label_encoder.pkl'))
    feature_names = joblib.load(os.path.join(BASE_DIR, 'models', 'features.pkl'))
    MODEL_LOADED = True
except Exception as e:
    MODEL_LOADED = False
    print(f"Model load error: {e}")

# ─── Database Setup ─────────────────────────────────────────────────────────

def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    conn = get_db()
    c = conn.cursor()
    c.executescript('''
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            employee_id TEXT UNIQUE NOT NULL,
            name TEXT NOT NULL,
            email TEXT UNIQUE NOT NULL,
            password TEXT NOT NULL,
            department TEXT NOT NULL,
            designation TEXT NOT NULL,
            join_date TEXT NOT NULL,
            role TEXT DEFAULT 'employee',
            phone TEXT,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        );

        CREATE TABLE IF NOT EXISTS attendance (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            employee_id TEXT NOT NULL,
            date TEXT NOT NULL,
            status TEXT NOT NULL,
            check_in TEXT,
            check_out TEXT,
            working_hours REAL DEFAULT 0,
            notes TEXT,
            marked_by TEXT DEFAULT 'self',
            UNIQUE(employee_id, date)
        );

        CREATE TABLE IF NOT EXISTS leaves (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            employee_id TEXT NOT NULL,
            from_date TEXT NOT NULL,
            to_date TEXT NOT NULL,
            reason TEXT NOT NULL,
            leave_type TEXT NOT NULL,
            status TEXT DEFAULT 'Pending',
            applied_on TEXT DEFAULT CURRENT_TIMESTAMP,
            reviewed_by TEXT,
            reviewed_on TEXT
        );
    ''')

    # Seed admin
    admin_pass = hashlib.sha256('admin123'.encode()).hexdigest()
    try:
        c.execute('''INSERT OR IGNORE INTO users 
                     (employee_id, name, email, password, department, designation, join_date, role)
                     VALUES (?, ?, ?, ?, ?, ?, ?, ?)''',
                  ('EMP001', 'Sarah Mitchell', 'admin@attendease.com', admin_pass,
                   'Human Resources', 'HR Manager', '2020-01-15', 'admin'))
    except:
        pass

    # Seed sample employees with attendance
    sample_employees = [
        ('EMP002', 'James Kowalski', 'james.k@attendease.com', 'Engineering', 'Senior Developer', '2021-03-10'),
        ('EMP003', 'Priya Nair', 'priya.n@attendease.com', 'Engineering', 'Frontend Developer', '2022-06-01'),
        ('EMP004', 'Marcus Thompson', 'marcus.t@attendease.com', 'Sales', 'Sales Executive', '2021-08-20'),
        ('EMP005', 'Aisha Patel', 'aisha.p@attendease.com', 'Marketing', 'Marketing Analyst', '2022-01-05'),
        ('EMP006', 'Chen Wei', 'chen.w@attendease.com', 'Engineering', 'Backend Developer', '2020-11-15'),
        ('EMP007', 'Fatima Al-Hassan', 'fatima.h@attendease.com', 'Finance', 'Financial Analyst', '2021-05-20'),
        ('EMP008', 'Ryan O\'Brien', 'ryan.o@attendease.com', 'Sales', 'Account Manager', '2023-02-14'),
    ]

    emp_pass = hashlib.sha256('pass123'.encode()).hexdigest()
    for emp in sample_employees:
        try:
            c.execute('''INSERT OR IGNORE INTO users 
                         (employee_id, name, email, password, department, designation, join_date, role)
                         VALUES (?, ?, ?, ?, ?, ?, ?, 'employee')''',
                      (emp[0], emp[1], emp[2], emp_pass, emp[3], emp[4], emp[5]))
        except Exception as e:
            print("seed error:", e)

    # Seed attendance for last 30 days
    today = date.today()
    statuses_map = {
        'EMP002': 0.92, 'EMP003': 0.88, 'EMP004': 0.65,
        'EMP005': 0.78, 'EMP006': 0.95, 'EMP007': 0.85, 'EMP008': 0.60
    }
    
    random.seed(42)
    for emp_id, rate in statuses_map.items():
        for i in range(60):
            d = today - timedelta(days=i+1)
            if d.weekday() >= 5:
                continue
            r = random.random()
            if r < rate:
                status = 'Present'
                check_in_h = random.randint(8, 10)
                check_in_m = random.randint(0, 59)
                ci = f"{check_in_h:02d}:{check_in_m:02d}"
                co_h = check_in_h + random.randint(7, 10)
                if co_h > 20: co_h = 20
                co = f"{co_h:02d}:{random.randint(0,59):02d}"
                wh = round(co_h - check_in_h + random.uniform(-0.5, 0.5), 2)
                if wh < 0: wh = 7.5
                if check_in_h > 9 or (check_in_h == 9 and check_in_m > 30):
                    status = 'Late'
            elif r < rate + 0.05:
                status = 'Half Day'
                ci, co = '09:00', '13:30'
                wh = 4.5
            else:
                status = 'Absent'
                ci, co, wh = None, None, 0

            try:
                c.execute('''INSERT OR IGNORE INTO attendance 
                             (employee_id, date, status, check_in, check_out, working_hours)
                             VALUES (?, ?, ?, ?, ?, ?)''',
                          (emp_id, d.strftime('%Y-%m-%d'), status, ci, co, wh))
            except:
                pass

    conn.commit()
    conn.close()

# ─── Helpers ────────────────────────────────────────────────────────────────

def hash_password(pw):
    return hashlib.sha256(pw.encode()).hexdigest()

def login_required(f):
    from functools import wraps
    @wraps(f)
    def decorated(*args, **kwargs):
        if 'user_id' not in session:
            return redirect(url_for('login'))
        return f(*args, **kwargs)
    return decorated

def admin_required(f):
    from functools import wraps
    @wraps(f)
    def decorated(*args, **kwargs):
        if 'user_id' not in session or session.get('role') != 'admin':
            return redirect(url_for('login'))
        return f(*args, **kwargs)
    return decorated

def get_employee_stats(employee_id, days=30):
    conn = get_db()
    c = conn.cursor()
    since = (date.today() - timedelta(days=days)).strftime('%Y-%m-%d')
    
    c.execute('''SELECT status, check_in, check_out, working_hours, date 
                 FROM attendance WHERE employee_id=? AND date>=? ORDER BY date''',
              (employee_id, since))
    rows = c.fetchall()
    conn.close()
    
    total = len(rows)
    present = sum(1 for r in rows if r['status'] in ('Present', 'Late'))
    late = sum(1 for r in rows if r['status'] == 'Late')
    absent = sum(1 for r in rows if r['status'] == 'Absent')
    half_day = sum(1 for r in rows if r['status'] == 'Half Day')
    hours_list = [r['working_hours'] for r in rows if r['working_hours'] and r['working_hours'] > 0]
    avg_hours = round(sum(hours_list) / len(hours_list), 2) if hours_list else 0

    monday_rows = [r for r in rows if datetime.strptime(r['date'], '%Y-%m-%d').weekday() == 0]
    friday_rows = [r for r in rows if datetime.strptime(r['date'], '%Y-%m-%d').weekday() == 4]
    
    mon_rate = sum(1 for r in monday_rows if r['status'] in ('Present','Late')) / len(monday_rows) if monday_rows else 0
    fri_rate = sum(1 for r in friday_rows if r['status'] in ('Present','Late')) / len(friday_rows) if friday_rows else 0
    
    streak = 0
    for r in reversed(rows):
        if r['status'] in ('Present', 'Late'):
            streak += 1
        else:
            break
    
    working_days = total
    att_pct = round((present / working_days * 100), 2) if working_days > 0 else 0

    return {
        'total_working_days': working_days,
        'days_present': present,
        'absences': absent,
        'late_arrivals': late,
        'avg_working_hours': avg_hours,
        'monday_rate': round(mon_rate, 3),
        'friday_rate': round(fri_rate, 3),
        'leave_frequency': absent,
        'max_streak': streak,
        'attendance_pct': att_pct
    }

def predict_employee_category(stats):
    if not MODEL_LOADED:
        return 'Unknown', [0.33, 0.33, 0.34]
    try:
        feat = pd.DataFrame([[stats[f] for f in feature_names]], columns=feature_names)
        pred = clf.predict(feat)[0]
        proba = clf.predict_proba(feat)[0]
        label = le.inverse_transform([pred])[0]
        return label, proba.tolist()
    except Exception as e:
        return 'Unknown', [0.33, 0.33, 0.34]

# ─── Routes: Auth ────────────────────────────────────────────────────────────

@app.route('/')
def index():
    if 'user_id' in session:
        if session.get('role') == 'admin':
            return redirect(url_for('admin_dashboard'))
        return redirect(url_for('employee_dashboard'))
    return redirect(url_for('login'))

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        email = request.form.get('email', '').strip()
        password = request.form.get('password', '').strip()
        conn = get_db()
        user = conn.execute('SELECT * FROM users WHERE email=? AND password=?',
                            (email, hash_password(password))).fetchone()
        conn.close()
        if user:
            session['user_id'] = user['id']
            session['employee_id'] = user['employee_id']
            session['name'] = user['name']
            session['role'] = user['role']
            session['department'] = user['department']
            if user['role'] == 'admin':
                return redirect(url_for('admin_dashboard'))
            return redirect(url_for('employee_dashboard'))
        flash('Invalid email or password. Please try again.', 'error')
    return render_template('login.html')

@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        name = request.form.get('name', '').strip()
        email = request.form.get('email', '').strip()
        password = request.form.get('password', '').strip()
        department = request.form.get('department', '').strip()
        designation = request.form.get('designation', '').strip()
        phone = request.form.get('phone', '').strip()

        conn = get_db()
        existing = conn.execute('SELECT id FROM users WHERE email=?', (email,)).fetchone()
        if existing:
            conn.close()
            flash('An account with this email already exists.', 'error')
            return render_template('register.html')

        # Generate employee ID
        last = conn.execute('SELECT employee_id FROM users ORDER BY id DESC LIMIT 1').fetchone()
        if last:
            try:
                num = int(last['employee_id'].replace('EMP', '')) + 1
            except:
                num = 100
        else:
            num = 9

        emp_id = f"EMP{num:03d}"
        conn.execute('''INSERT INTO users (employee_id, name, email, password, department, designation, join_date, phone)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?)''',
                     (emp_id, name, email, hash_password(password), department, designation,
                      date.today().strftime('%Y-%m-%d'), phone))
        conn.commit()
        conn.close()
        flash(f'Account created! Your Employee ID is {emp_id}. You can now log in.', 'success')
        return redirect(url_for('login'))
    return render_template('register.html')

@app.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('login'))

# ─── Employee Routes ─────────────────────────────────────────────────────────

@app.route('/dashboard')
@login_required
def employee_dashboard():
    emp_id = session['employee_id']
    conn = get_db()
    user = conn.execute('SELECT * FROM users WHERE employee_id=?', (emp_id,)).fetchone()
    today_str = date.today().strftime('%Y-%m-%d')
    today_att = conn.execute('SELECT * FROM attendance WHERE employee_id=? AND date=?',
                             (emp_id, today_str)).fetchone()

    # Monthly stats
    month_start = date.today().replace(day=1).strftime('%Y-%m-%d')
    monthly = conn.execute('''SELECT status, COUNT(*) as cnt FROM attendance 
                               WHERE employee_id=? AND date>=? GROUP BY status''',
                           (emp_id, month_start)).fetchall()
    
    # Recent 7 days
    recent = conn.execute('''SELECT date, status, check_in, check_out, working_hours 
                              FROM attendance WHERE employee_id=? ORDER BY date DESC LIMIT 7''',
                          (emp_id,)).fetchall()

    # Pending leaves
    pending_leave = conn.execute('''SELECT COUNT(*) as cnt FROM leaves WHERE employee_id=? AND status='Pending' ''',
                                 (emp_id,)).fetchone()['cnt']
    conn.close()

    stats_map = {r['status']: r['cnt'] for r in monthly}
    total_month = sum(stats_map.values())
    present_count = stats_map.get('Present', 0) + stats_map.get('Late', 0)
    att_pct = round(present_count / total_month * 100, 1) if total_month else 0

    return render_template('employee_dashboard.html',
                           user=dict(user),
                           today_att=dict(today_att) if today_att else None,
                           stats_map=stats_map,
                           att_pct=att_pct,
                           present_count=present_count,
                           total_month=total_month,
                           recent=recent,
                           pending_leave=pending_leave,
                           today=today_str)

@app.route('/mark_attendance', methods=['POST'])
@login_required
def mark_attendance():
    emp_id = session['employee_id']
    today_str = date.today().strftime('%Y-%m-%d')
    action = request.form.get('action')
    conn = get_db()
    existing = conn.execute('SELECT * FROM attendance WHERE employee_id=? AND date=?',
                            (emp_id, today_str)).fetchone()

    now = datetime.now().strftime('%H:%M')

    if action == 'checkin' and not existing:
        hour = datetime.now().hour
        minute = datetime.now().minute
        status = 'Late' if (hour > 9 or (hour == 9 and minute > 30)) else 'Present'
        conn.execute('''INSERT INTO attendance (employee_id, date, status, check_in)
                        VALUES (?, ?, ?, ?)''', (emp_id, today_str, status, now))
        conn.commit()
        conn.close()
        return jsonify({'success': True, 'message': f'Checked in at {now}', 'status': status})

    elif action == 'checkout' and existing and not existing['check_out']:
        ci = existing['check_in']
        try:
            ci_dt = datetime.strptime(ci, '%H:%M')
            co_dt = datetime.strptime(now, '%H:%M')
            wh = round((co_dt - ci_dt).seconds / 3600, 2)
        except:
            wh = 0
        conn.execute('''UPDATE attendance SET check_out=?, working_hours=? 
                        WHERE employee_id=? AND date=?''',
                     (now, wh, emp_id, today_str))
        conn.commit()
        conn.close()
        return jsonify({'success': True, 'message': f'Checked out at {now}', 'hours': wh})

    conn.close()
    return jsonify({'success': False, 'message': 'Action not applicable'})

@app.route('/my_attendance')
@login_required
def my_attendance():
    emp_id = session['employee_id']
    month = request.args.get('month', date.today().strftime('%Y-%m'))
    conn = get_db()
    records = conn.execute('''SELECT * FROM attendance WHERE employee_id=? AND date LIKE ? ORDER BY date DESC''',
                           (emp_id, f'{month}%')).fetchall()
    user = conn.execute('SELECT * FROM users WHERE employee_id=?', (emp_id,)).fetchone()
    conn.close()
    return render_template('my_attendance.html', records=records, user=dict(user), month=month)

@app.route('/apply_leave', methods=['GET', 'POST'])
@login_required
def apply_leave():
    emp_id = session['employee_id']
    if request.method == 'POST':
        from_date = request.form.get('from_date')
        to_date = request.form.get('to_date')
        leave_type = request.form.get('leave_type')
        reason = request.form.get('reason')
        conn = get_db()
        conn.execute('''INSERT INTO leaves (employee_id, from_date, to_date, reason, leave_type)
                        VALUES (?, ?, ?, ?, ?)''',
                     (emp_id, from_date, to_date, reason, leave_type))
        conn.commit()
        conn.close()
        flash('Leave application submitted successfully!', 'success')
        return redirect(url_for('apply_leave'))
    conn = get_db()
    leaves = conn.execute('''SELECT * FROM leaves WHERE employee_id=? ORDER BY applied_on DESC LIMIT 10''',
                          (emp_id,)).fetchall()
    conn.close()
    return render_template('apply_leave.html', leaves=leaves)

# ─── Admin Routes ─────────────────────────────────────────────────────────────

@app.route('/admin')
@admin_required
def admin_dashboard():
    conn = get_db()
    total_emp = conn.execute("SELECT COUNT(*) as cnt FROM users WHERE role='employee'").fetchone()['cnt']
    today_str = date.today().strftime('%Y-%m-%d')
    today_present = conn.execute("SELECT COUNT(*) as cnt FROM attendance WHERE date=? AND status IN ('Present','Late')",
                                 (today_str,)).fetchone()['cnt']
    today_absent = conn.execute("SELECT COUNT(*) as cnt FROM attendance WHERE date=? AND status='Absent'",
                                (today_str,)).fetchone()['cnt']
    today_late = conn.execute("SELECT COUNT(*) as cnt FROM attendance WHERE date=? AND status='Late'",
                              (today_str,)).fetchone()['cnt']
    pending_leaves = conn.execute("SELECT COUNT(*) as cnt FROM leaves WHERE status='Pending'").fetchone()['cnt']

    # Department-wise today
    dept_stats = conn.execute('''
        SELECT u.department, 
               SUM(CASE WHEN a.status IN ('Present','Late') THEN 1 ELSE 0 END) as present,
               COUNT(DISTINCT u.employee_id) as total
        FROM users u
        LEFT JOIN attendance a ON u.employee_id=a.employee_id AND a.date=?
        WHERE u.role='employee'
        GROUP BY u.department
    ''', (today_str,)).fetchall()

    # Recent records
    recent_records = conn.execute('''
        SELECT a.*, u.name, u.department FROM attendance a
        JOIN users u ON a.employee_id=u.employee_id
        WHERE a.date=? ORDER BY a.check_in DESC LIMIT 10
    ''', (today_str,)).fetchall()

    # Last 7 days trend
    trend_data = []
    for i in range(6, -1, -1):
        d = (date.today() - timedelta(days=i)).strftime('%Y-%m-%d')
        cnt = conn.execute("SELECT COUNT(*) as cnt FROM attendance WHERE date=? AND status IN ('Present','Late')",
                           (d,)).fetchone()['cnt']
        trend_data.append({'date': d, 'present': cnt})

    conn.close()
    return render_template('admin_dashboard.html',
                           total_emp=total_emp,
                           today_present=today_present,
                           today_absent=today_absent,
                           today_late=today_late,
                           pending_leaves=pending_leaves,
                           dept_stats=dept_stats,
                           recent_records=recent_records,
                           trend_data=json.dumps(trend_data),
                           today=today_str)

@app.route('/admin/employees')
@admin_required
def admin_employees():
    conn = get_db()
    employees = conn.execute("SELECT * FROM users WHERE role='employee' ORDER BY name").fetchall()
    today_str = date.today().strftime('%Y-%m-%d')
    emp_list = []
    for emp in employees:
        att = conn.execute("SELECT status FROM attendance WHERE employee_id=? AND date=?",
                           (emp['employee_id'], today_str)).fetchone()
        today_status = att['status'] if att else 'Not Marked'
        emp_list.append({**dict(emp), 'today_status': today_status})
    conn.close()
    return render_template('admin_employees.html', employees=emp_list)

@app.route('/admin/attendance')
@admin_required
def admin_attendance():
    month = request.args.get('month', date.today().strftime('%Y-%m'))
    dept = request.args.get('dept', '')
    conn = get_db()
    query = '''SELECT a.*, u.name, u.department, u.designation FROM attendance a
               JOIN users u ON a.employee_id=u.employee_id
               WHERE a.date LIKE ?'''
    params = [f'{month}%']
    if dept:
        query += ' AND u.department=?'
        params.append(dept)
    query += ' ORDER BY a.date DESC, u.name'
    records = conn.execute(query, params).fetchall()
    depts = conn.execute("SELECT DISTINCT department FROM users WHERE role='employee' ORDER BY department").fetchall()
    conn.close()
    return render_template('admin_attendance.html', records=records, month=month, dept=dept,
                           depts=[d['department'] for d in depts])

@app.route('/admin/mark_attendance', methods=['POST'])
@admin_required
def admin_mark_attendance():
    data = request.get_json()
    emp_id = data.get('employee_id')
    att_date = data.get('date')
    status = data.get('status')
    check_in = data.get('check_in', '')
    check_out = data.get('check_out', '')
    
    wh = 0
    if check_in and check_out:
        try:
            ci = datetime.strptime(check_in, '%H:%M')
            co = datetime.strptime(check_out, '%H:%M')
            wh = round((co - ci).seconds / 3600, 2)
        except:
            pass

    conn = get_db()
    conn.execute('''INSERT INTO attendance (employee_id, date, status, check_in, check_out, working_hours, marked_by)
                    VALUES (?, ?, ?, ?, ?, ?, 'admin')
                    ON CONFLICT(employee_id, date) DO UPDATE SET
                    status=excluded.status, check_in=excluded.check_in,
                    check_out=excluded.check_out, working_hours=excluded.working_hours,
                    marked_by='admin' ''',
                 (emp_id, att_date, status, check_in or None, check_out or None, wh))
    conn.commit()
    conn.close()
    return jsonify({'success': True})

@app.route('/admin/leaves')
@admin_required
def admin_leaves():
    conn = get_db()
    leaves = conn.execute('''SELECT l.*, u.name, u.department FROM leaves l
                             JOIN users u ON l.employee_id=u.employee_id
                             ORDER BY l.applied_on DESC''').fetchall()
    conn.close()
    return render_template('admin_leaves.html', leaves=leaves)

@app.route('/admin/review_leave', methods=['POST'])
@admin_required
def review_leave():
    data = request.get_json()
    leave_id = data.get('leave_id')
    action = data.get('action')  # Approved / Rejected
    conn = get_db()
    conn.execute('''UPDATE leaves SET status=?, reviewed_by=?, reviewed_on=CURRENT_TIMESTAMP
                    WHERE id=?''',
                 (action, session['name'], leave_id))
    conn.commit()
    conn.close()
    return jsonify({'success': True})

@app.route('/admin/employee_report/<emp_id>')
@admin_required
def employee_report(emp_id):
    conn = get_db()
    user = conn.execute('SELECT * FROM users WHERE employee_id=?', (emp_id,)).fetchone()
    if not user:
        return redirect(url_for('admin_employees'))
    
    records = conn.execute('''SELECT * FROM attendance WHERE employee_id=? ORDER BY date DESC LIMIT 60''',
                           (emp_id,)).fetchall()
    conn.close()

    stats = get_employee_stats(emp_id, days=30)
    category, proba = predict_employee_category(stats)
    
    proba_map = {}
    if MODEL_LOADED:
        for i, cls in enumerate(le.classes_):
            proba_map[cls] = round(proba[i] * 100, 1)
    
    return render_template('employee_report.html',
                           user=dict(user),
                           records=records,
                           stats=stats,
                           category=category,
                           proba_map=proba_map)

@app.route('/admin/generate_insight/<emp_id>', methods=['POST'])
@admin_required
def generate_insight(emp_id):
    conn = get_db()
    user = conn.execute('SELECT * FROM users WHERE employee_id=?', (emp_id,)).fetchone()
    conn.close()
    if not user:
        return jsonify({'error': 'Employee not found'})
    
    stats = get_employee_stats(emp_id, days=30)
    category, _ = predict_employee_category(stats)

    prompt = f"""You are an HR analyst writing a professional attendance behavior report for an employee record system.

Employee: {user['name']}
Department: {user['department']}
Designation: {user['designation']}

Attendance Statistics (Last 30 Working Days):
- Total working days tracked: {stats['total_working_days']}
- Days present: {stats['days_present']}
- Absences: {stats['absences']}
- Late arrivals: {stats['late_arrivals']}
- Average working hours per day: {stats['avg_working_hours']}
- Monday attendance rate: {round(stats['monday_rate']*100,1)}%
- Friday attendance rate: {round(stats['friday_rate']*100,1)}%
- Overall attendance percentage: {stats['attendance_pct']}%
- Current consecutive attendance streak: {stats['max_streak']} days
- Behavior classification: {category}

Write a 3-paragraph professional HR attendance insight report. 
Paragraph 1: Summarize the employee's overall attendance pattern and reliability.
Paragraph 2: Highlight specific patterns (day-of-week trends, punctuality, working hours consistency).
Paragraph 3: Provide specific, actionable HR recommendations.

Write professionally but warmly. Do NOT use any technical jargon like "ML model" or "algorithm." Speak naturally as an HR professional would. Keep it concise - 3 short paragraphs total."""

    api_key = os.environ.get('ANTHROPIC_API_KEY', '')

    def build_fallback_insight(user, stats, category):
        name = user['name']
        dept = user['department']
        pct = stats['attendance_pct']
        present = stats['days_present']
        total = stats['total_working_days']
        absent = stats['absences']
        late = stats['late_arrivals']
        avg_h = stats['avg_working_hours']
        mon = round(stats['monday_rate'] * 100)
        fri = round(stats['friday_rate'] * 100)
        streak = stats['max_streak']

        if category == 'Regular':
            p1 = (f"{name} from the {dept} department has demonstrated a strong and consistent attendance record over the past 30 working days, "
                  f"with {present} out of {total} days present ({pct}% attendance rate). This level of commitment reflects positively on their reliability and dedication to the team.")
            p2 = (f"Their weekly attendance pattern is stable, with Monday and Friday rates at {mon}% and {fri}% respectively, "
                  f"indicating they maintain regular habits throughout the week. Average working hours of {avg_h} per day are within expected range, "
                  f"and a best streak of {streak} consecutive days shows sustained effort.")
            p3 = (f"No immediate HR intervention is required. It is recommended to acknowledge {name}'s consistent attendance during performance reviews "
                  f"and consider them for roles that reward reliability. Continue monitoring monthly to sustain this trend.")
        elif category == 'At-Risk':
            p1 = (f"{name} from the {dept} department has recorded {absent} absences over the past 30 working days, "
                  f"resulting in an attendance rate of {pct}%. This pattern places them in the at-risk category and warrants prompt attention from the HR team.")
            p2 = (f"Monday attendance stands at {mon}% and Friday at {fri}%, suggesting possible extended-weekend tendencies. "
                  f"Late arrivals on {late} occasions, combined with an average of {avg_h} working hours per day, "
                  f"indicate a pattern that may be affecting team productivity.")
            p3 = (f"It is recommended that HR schedule a confidential one-on-one conversation with {name} to understand any personal or work-related challenges. "
                  f"A short-term attendance improvement plan with clear milestones should be drawn up and reviewed over the next 30 days.")
        else:
            p1 = (f"{name} from the {dept} department shows an irregular attendance pattern, with {present} days present and {absent} absences "
                  f"over the tracked period ({pct}% attendance). While not critical, the inconsistency warrants closer monitoring.")
            p2 = (f"Day-of-week analysis reveals Monday attendance at {mon}% and Friday at {fri}%, pointing to some variability at the start and end of the work week. "
                  f"Late arrivals on {late} occasions and an average of {avg_h} working hours suggest occasional lapses in punctuality and sustained effort.")
            p3 = (f"HR should have an informal check-in with {name} to discuss current workload and any external factors affecting attendance. "
                  f"Setting clear expectations and offering flexible support where appropriate may help bring attendance to a more consistent level.")

        return f"{p1}\n\n{p2}\n\n{p3}"

    if not api_key:
        fallback = build_fallback_insight(dict(user), stats, category)
        return jsonify({'insight': fallback, 'category': category})

    try:
        resp = requests.post(
            "https://api.anthropic.com/v1/messages",
            headers={
                "Content-Type": "application/json",
                "x-api-key": api_key,
                "anthropic-version": "2023-06-01"
            },
            json={
                "model": "claude-sonnet-4-6",
                "max_tokens": 600,
                "messages": [{"role": "user", "content": prompt}]
            },
            timeout=30
        )
        data = resp.json()
        insight = data['content'][0]['text']
    except Exception:
        insight = build_fallback_insight(dict(user), stats, category)

    return jsonify({'insight': insight, 'category': category})

# ─── API Endpoints ────────────────────────────────────────────────────────────

@app.route('/api/attendance_chart')
@login_required
def attendance_chart():
    emp_id = session['employee_id']
    since = (date.today() - timedelta(days=29)).strftime('%Y-%m-%d')
    conn = get_db()
    rows = conn.execute('''SELECT date, status FROM attendance 
                           WHERE employee_id=? AND date>=? ORDER BY date''',
                        (emp_id, since)).fetchall()
    conn.close()
    return jsonify([{'date': r['date'], 'status': r['status']} for r in rows])

@app.route('/api/admin/dept_chart')
@admin_required
def dept_chart():
    conn = get_db()
    since = (date.today() - timedelta(days=29)).strftime('%Y-%m-%d')
    data = conn.execute('''
        SELECT u.department,
               COUNT(*) as total,
               SUM(CASE WHEN a.status IN ('Present','Late') THEN 1 ELSE 0 END) as present
        FROM attendance a JOIN users u ON a.employee_id=u.employee_id
        WHERE a.date>=? AND u.role='employee'
        GROUP BY u.department
    ''', (since,)).fetchall()
    conn.close()
    return jsonify([{'dept': r['department'], 'total': r['total'], 'present': r['present']} for r in data])

if __name__ == '__main__':
    init_db()
    port = int(os.environ.get('PORT', 5000))
    debug = os.environ.get('FLASK_ENV') != 'production'
    app.run(debug=debug, host='0.0.0.0', port=port)
