import hashlib
from sqlalchemy import or_
from model import db, User, Setting, RoleEnum
from datetime import datetime,date
from model import db, User, Level,Attendance, Term, ScoreColumn, Classroom, Setting, Enrollment, Score, Invoice, InvoiceStatus, RoleEnum

def hash_password(password):
    return hashlib.md5(password.strip().encode("utf-8")).hexdigest()


def add_user(name, username, password, phone=None, email=None, role=RoleEnum.STUDENT):
    try:
        u = User(
            name=name.strip(),
            username=username.strip().lower(),
            password=hash_password(password),
            phone=phone.strip() if phone else None,
            email=email.strip().lower() if email else None,
            role=role
        )
        db.session.add(u)
        db.session.commit()
        return u
    except Exception as e:
        db.session.rollback()
        print("LỖI LƯU USER:", e)
        raise e


def auth_user(username, password):
    username = username.strip().lower()
    password = hash_password(password)
    return User.query.filter(
        or_(User.username == username, User.email == username),
        User.password == password,
        User.active == True
    ).first()


def get_user_by_id(user_id):
    return db.session.get(User, int(user_id))


def email_exists(email):
    return User.query.filter_by(email=email.strip().lower()).first() is not None


def phone_exists(phone):
    return User.query.filter_by(phone=phone.strip()).first() is not None


def get_setting(name, default=None):
    s = Setting.query.filter_by(name=name).first()
    return s.value if s else default


# hàm tìm và cập nhật mật khẩu
def get_user_by_email_and_phone(email, phone):
    return User.query.filter_by(
        email=email.strip().lower(),
        phone=phone.strip(),
        active=True
    ).first()


def update_password(user, new_password):
    user.password = hash_password(new_password)
    db.session.commit()


def get_all_levels():
    return Level.query.filter_by(active=True).all()


def get_all_terms():
    return Term.query.order_by(Term.id.desc()).all()


def get_current_term():
    return Term.query.filter_by(is_current=True).first() or Term.query.order_by(Term.id.desc()).first()


def get_open_classes(keyword="", level_id=None):
    q = Classroom.query.filter_by(active=True)
    if keyword:
        q = q.filter(Classroom.name.ilike(f"%{keyword.strip()}%"))
    if level_id:
        q = q.filter(Classroom.level_id == int(level_id))
    return q.all()


def enroll_student(student_id, class_id):
    classroom = db.session.get(Classroom, int(class_id))
    if not classroom or not classroom.active:
        return False, "Khóa học không tồn tại hoặc đã đóng."

    # Kiểm tra đã đăng ký chưa
    existed = Enrollment.query.filter_by(student_id=student_id, class_id=classroom.id).first()
    if existed:
        return False, "Bạn đã đăng ký khóa học này rồi!"

    # Kiểm tra sĩ số tối đa từ bảng settings
    max_students = int(get_setting("max_students", 25))
    if len(classroom.enrollments) >= max_students:
        return False, "Lớp học đã đủ sĩ số tối đa!"

    try:
        enrollment = Enrollment(student_id=student_id, class_id=classroom.id, registered_at=datetime.now())
        db.session.add(enrollment)
        db.session.flush()  # Lấy enrollment.id để tạo hóa đơn

        # Tự động tạo hóa đơn học phí trạng thái Chưa nộp (UNPAID)
        invoice = Invoice(
            enrollment_id=enrollment.id,
            amount=classroom.level.tuition,
            status=InvoiceStatus.UNPAID
        )
        db.session.add(invoice)
        db.session.commit()
        return True, f"Đăng ký thành công khóa {classroom.name}! Vui lòng hoàn tất học phí tại trung tâm."
    except Exception as e:
        db.session.rollback()
        return False, "Có lỗi xảy ra khi đăng ký, vui lòng thử lại."


def get_student_enrollments(student_id):
    return Enrollment.query.filter_by(student_id=student_id).order_by(Enrollment.registered_at.desc()).all()


def get_student_grades(student_id, term_id):
    term = db.session.get(Term, int(term_id)) if term_id else get_current_term()
    if not term:
        return [], [], 5.0

    pass_score = float(get_setting("pass_score", 5.0))
    columns = ScoreColumn.query.filter_by(term_id=term.id).order_by(ScoreColumn.position.asc()).all()

    enrollments = (Enrollment.query
                   .join(Classroom)
                   .filter(Enrollment.student_id == student_id, Classroom.term_id == term.id)
                   .all())

    results = []
    for enr in enrollments:
        score_map = {s.score_column_id: s.value for s in enr.scores}
        col_items = []
        total_weighted = 0.0
        total_weight = 0.0
        has_all_scores = len(columns) > 0

        for col in columns:
            val = score_map.get(col.id)
            col_items.append({"name": col.name, "value": val})
            if val is not None:
                total_weighted += val * col.weight
                total_weight += col.weight
            else:
                has_all_scores = False

        avg = round(total_weighted / total_weight, 1) if (has_all_scores and total_weight > 0) else None
        passed = (avg >= pass_score) if avg is not None else None

        results.append({
            "class_name": enr.classroom.name,
            "teacher_name": enr.classroom.teacher.name,
            "columns": col_items,
            "avg": avg,
            "passed": passed
        })

    return columns, results, pass_score


# Hàm lấy số lượng học viên, giáo viên và sĩ số tối đa từ CSDL cho trang giới thiệu
def get_about_stats():
    student_count = User.query.filter_by(role=RoleEnum.STUDENT, active=True).count()
    teacher_count = User.query.filter_by(role=RoleEnum.TEACHER, active=True).count()
    max_students = get_setting("max_students", "25")
    levels = Level.query.filter_by(active=True).all()
    return {
        "student_count": student_count,
        "teacher_count": teacher_count,
        "max_students": max_students,
        "levels": levels
    }


def get_max_class_size():
    setting = Setting.query.first()
    return getattr(setting, 'max_students', getattr(setting, 'si_so_toi_da', 25)) if setting else 25


def get_classes_by_teacher(teacher_id):
    return Classroom.query.filter_by(teacher_id=teacher_id, active=True).all()

def get_all_terms():
    return Term.query.filter_by(active=True).order_by(Term.id.desc()).all()


def get_students_in_class(class_id):
    rows = db.session.query(Enrollment, User)\
        .join(User, Enrollment.student_id == User.id)\
        .filter(Enrollment.class_id == class_id).all()
    return [{'enrollment_id': e.id, 'student_id': u.id, 'name': u.name} for e, u in rows]


def get_score_columns(term_id=None):
    if term_id and hasattr(ScoreColumn, 'term_id'):
        cols = ScoreColumn.query.filter_by(term_id=term_id).all()
        if cols:
            return cols
    return ScoreColumn.query.all()


def get_class_scores(class_id, term_id=None):
    col_ids = [c.id for c in get_score_columns(term_id)]
    enr_ids = [e.id for e in Enrollment.query.filter_by(class_id=class_id).all()]
    if not col_ids or not enr_ids:
        return {}
    records = Score.query.filter(
        Score.enrollment_id.in_(enr_ids),
        Score.score_column_id.in_(col_ids)
    ).all()
    return {(r.enrollment_id, r.score_column_id): getattr(r, 'score', getattr(r, 'value', None)) for r in records}


def save_class_scores(class_id, term_id, form_data):
    students = get_students_in_class(class_id)
    columns = get_score_columns(term_id)

    for st in students:
        enr_id = st['enrollment_id']
        for col in columns:
            raw = form_data.get(f'diem_{enr_id}_{col.id}', '').strip()
            rec = Score.query.filter_by(enrollment_id=enr_id, score_column_id=col.id).first()

            if raw == '':
                if rec:
                    db.session.delete(rec)
            else:
                val = float(raw)
                if not (0 <= val <= 10):
                    raise ValueError(f"Điểm của {st['name']} phải từ 0 đến 10!")
                if rec:
                    if hasattr(rec, 'score'):
                        rec.score = val
                    else:
                        rec.value = val
                else:
                    kwargs = {'enrollment_id': enr_id, 'score_column_id': col.id}
                    if hasattr(Score, 'score'):
                        kwargs['score'] = val
                    else:
                        kwargs['value'] = val
                    db.session.add(Score(**kwargs))

    db.session.commit()


def get_attendance_sessions(class_id):
    enr_ids = [e.id for e in Enrollment.query.filter_by(class_id=class_id).all()]
    date_col = getattr(Attendance, 'date', getattr(Attendance, 'session_date', None))
    date_set = {date.today()}
    if enr_ids and date_col is not None:
        for (d,) in db.session.query(date_col).filter(Attendance.enrollment_id.in_(enr_ids)).distinct().all():
            if d:
                date_set.add(d.date() if hasattr(d, 'date') else d)
    sessions = [{'ngay': d.isoformat(), 'nhan': f"Buổi {i} ({d.strftime('%d/%m/%Y')})"}
                for i, d in enumerate(sorted(date_set), start=1)]
    return list(reversed(sessions))


def get_attendance_by_date(class_id, target_date):
    enr_ids = [e.id for e in Enrollment.query.filter_by(class_id=class_id).all()]
    if not enr_ids:
        return {}
    records = Attendance.query.filter(
        Attendance.enrollment_id.in_(enr_ids),
        Attendance.date == target_date
    ).all()
    return {r.enrollment_id: bool(r.present) for r in records}

def save_class_attendance(class_id, target_date, form_data):
    for st in get_students_in_class(class_id):
        enr_id = st['enrollment_id']
        is_present = form_data.get(f'att_{enr_id}', '1') == '1'
        rec = Attendance.query.filter_by(
            enrollment_id=enr_id,
            date=target_date
        ).first()
        if rec:
            rec.present = is_present
        else:
            db.session.add(Attendance(
                enrollment_id=enr_id,
                date=target_date,
                present=is_present
            ))
    db.session.commit()