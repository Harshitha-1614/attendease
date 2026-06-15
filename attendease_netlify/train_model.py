import pandas as pd
import numpy as np
from sklearn.ensemble import RandomForestClassifier
from sklearn.model_selection import train_test_split
from sklearn.preprocessing import LabelEncoder
from sklearn.metrics import accuracy_score, confusion_matrix, classification_report
import joblib
import os

np.random.seed(42)
n_samples = 800

def generate_dataset():
    records = []
    for i in range(n_samples):
        cat = np.random.choice(['Regular', 'At-Risk', 'Irregular'], p=[0.5, 0.25, 0.25])
        
        if cat == 'Regular':
            total_days = np.random.randint(20, 26)
            absences = np.random.randint(0, 3)
            late_arrivals = np.random.randint(0, 3)
            avg_hours = np.random.uniform(7.5, 9.5)
            monday_attendance = np.random.uniform(0.85, 1.0)
            friday_attendance = np.random.uniform(0.80, 1.0)
            leave_freq = np.random.randint(0, 2)
            streak = np.random.randint(10, 25)
        elif cat == 'At-Risk':
            total_days = np.random.randint(20, 26)
            absences = np.random.randint(6, 15)
            late_arrivals = np.random.randint(4, 12)
            avg_hours = np.random.uniform(4.5, 7.0)
            monday_attendance = np.random.uniform(0.4, 0.7)
            friday_attendance = np.random.uniform(0.4, 0.65)
            leave_freq = np.random.randint(3, 8)
            streak = np.random.randint(0, 5)
        else:
            total_days = np.random.randint(20, 26)
            absences = np.random.randint(3, 8)
            late_arrivals = np.random.randint(2, 8)
            avg_hours = np.random.uniform(5.5, 8.5)
            monday_attendance = np.random.uniform(0.55, 0.85)
            friday_attendance = np.random.uniform(0.5, 0.80)
            leave_freq = np.random.randint(1, 5)
            streak = np.random.randint(3, 12)

        present_days = total_days - absences
        attendance_pct = round((present_days / total_days) * 100, 2)

        records.append({
            'total_working_days': total_days,
            'days_present': max(0, present_days),
            'absences': absences,
            'late_arrivals': late_arrivals,
            'avg_working_hours': round(avg_hours, 2),
            'monday_rate': round(monday_attendance, 3),
            'friday_rate': round(friday_attendance, 3),
            'leave_frequency': leave_freq,
            'max_streak': streak,
            'attendance_pct': attendance_pct,
            'category': cat
        })

    return pd.DataFrame(records)

df = generate_dataset()
df.to_csv('/home/claude/attendance_system/data/attendance_dataset.csv', index=False)
print(f"Dataset created: {len(df)} records")
print(df['category'].value_counts())

le = LabelEncoder()
df['category_encoded'] = le.fit_transform(df['category'])

features = ['total_working_days', 'days_present', 'absences', 'late_arrivals',
            'avg_working_hours', 'monday_rate', 'friday_rate',
            'leave_frequency', 'max_streak', 'attendance_pct']

X = df[features]
y = df['category_encoded']

X_train, X_test, y_train, y_test = train_test_split(X, y, test_size=0.2, random_state=42, stratify=y)

clf = RandomForestClassifier(n_estimators=100, max_depth=10, random_state=42, class_weight='balanced')
clf.fit(X_train, y_train)

y_pred = clf.predict(X_test)
acc = accuracy_score(y_test, y_pred)
print(f"\nModel Accuracy: {acc:.4f}")
print("\nClassification Report:")
print(classification_report(y_test, y_pred, target_names=le.classes_))
print("\nConfusion Matrix:")
print(confusion_matrix(y_test, y_pred))

os.makedirs('/home/claude/attendance_system/models', exist_ok=True)
joblib.dump(clf, '/home/claude/attendance_system/models/rf_model.pkl')
joblib.dump(le, '/home/claude/attendance_system/models/label_encoder.pkl')
joblib.dump(features, '/home/claude/attendance_system/models/features.pkl')
print("\nModel saved successfully!")
