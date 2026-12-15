import hashlib
from sqlalchemy import or_
from model import db, User, Setting, RoleEnum
from datetime import datetime, date
from model import db, User, Level, Attendance, Term, ScoreColumn, Classroom, Setting, Enrollment, Score, Invoice, \
    InvoiceStatus, RoleEnum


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
    rows = db.session.query(Enrollment, User) \
        .join(User, Enrollment.student_id == User.id) \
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


# Tran

from datetime import datetime, date
from model import (db, User, RoleEnum, Level, Term, ScoreColumn, Classroom, Setting,
                   Enrollment, Score, Invoice, InvoiceStatus)


# ---------- tiện ích chung ----------
def admin_to_float(s):
    try:
        return float(str(s).strip().replace(",", "."))
    except (ValueError, TypeError):
        return None


def admin_parse_date(s):
    try:
        return datetime.strptime(s, "%Y-%m-%d").date()
    except (ValueError, TypeError):
        return None


def admin_fmt_money(v):
    return "{:,.0f}".format(v or 0).replace(",", ".")


def admin_fmt_million(v):
    """24000000 -> '24', 1500000 -> '1.5' (đơn vị: triệu đồng)."""
    return ("%.1f" % ((v or 0) / 1000000)).rstrip("0").rstrip(".") or "0"


def admin_max_students():
    try:
        return int(get_setting("max_students", 25))
    except (ValueError, TypeError):
        return 25


def admin_pass_score():
    v = admin_to_float(get_setting("pass_score", "5.0"))
    return 5.0 if v is None else v


def admin_biggest_class_size():
    return max([len(c.enrollments) for c in Classroom.query.all()] or [0])


# ========================================TAB HÓA ĐƠN=============================================
def admin_invoice_form_data():
    """HoaDon_Load: danh sách học viên + các khóa học của từng học viên (kèm hóa đơn nếu có)."""
    students, student_courses = [], {}
    for e in Enrollment.query.order_by(Enrollment.registered_at.desc()).all():
        inv = e.invoice
        key = str(e.student_id)
        if key not in student_courses:
            student_courses[key] = []
            students.append({"id": e.student_id, "name": e.student.name})
        student_courses[key].append({
            "enrollment_id": e.id,
            "class_name": e.classroom.name,
            "level": e.classroom.level.name,
            "amount": inv.amount if inv else e.classroom.level.tuition,
            "invoice_id": inv.id if inv else None,
            "status": inv.status.name if inv else None,
        })
    students.sort(key=lambda s: s["name"].lower())
    return students, student_courses


def admin_get_invoices(limit=200):
    """Hóa đơn gần đây (mới nhất trước)."""
    rows = []
    for inv in Invoice.query.order_by(Invoice.id.desc()).limit(limit).all():
        e = inv.enrollment
        d = inv.paid_date or inv.created_at.date()
        rows.append({
            "id": inv.id, "code": inv.code,
            "student_id": e.student_id, "student_name": e.student.name,
            "enrollment_id": e.id, "class_name": e.classroom.name, "level": e.classroom.level.name,
            "date_text": d.strftime("%d/%m/%Y"),
            "date_iso": inv.paid_date.isoformat() if inv.paid_date else "",
            "amount": inv.amount, "amount_text": admin_fmt_money(inv.amount),
            "status": inv.status.name,
        })
    return rows


def admin_save_invoice(form):
    """LapHoaDon_Click. Trả về (ok, thông_báo, hóa_đơn)."""
    paid = form.get("status") == "paid"
    paid_date = admin_parse_date(form.get("paid_date"))
    if paid and not paid_date:
        return False, "Ngày nộp là bắt buộc khi chọn 'Đã thanh toán'.", None
    try:
        inv_id = form.get("invoice_id", type=int)
        if inv_id:                                           # đang xem hóa đơn cũ -> cập nhật trạng thái
            inv = db.session.get(Invoice, inv_id)
            if not inv:
                return False, "Không tìm thấy hóa đơn.", None
            msg = "Đã cập nhật hóa đơn %s."
        else:                                                # lập hóa đơn cho một lượt đăng ký
            enr_id = form.get("enrollment_id", type=int)
            if not form.get("student_id") or not enr_id:
                return False, "Vui lòng chọn học viên và khóa học.", None
            enr = db.session.get(Enrollment, enr_id)
            if not enr:
                return False, "Không tìm thấy lượt đăng ký.", None
            inv = enr.invoice
            if inv is not None and inv.status == InvoiceStatus.PAID:
                return False, "Đăng ký này đã có hóa đơn (đã thanh toán).", None
            if inv is None:                                  # lượt đăng ký cũ chưa có hóa đơn
                inv = Invoice(enrollment_id=enr.id, amount=enr.classroom.level.tuition)
                db.session.add(inv)
            msg = "Lập hóa đơn %s thành công."
        inv.status = InvoiceStatus.PAID if paid else InvoiceStatus.UNPAID
        inv.paid_date = paid_date if paid else None
        db.session.commit()
        return True, msg % inv.code, inv
    except Exception:
        db.session.rollback()
        return False, "Lưu hóa đơn thất bại, vui lòng thử lại.", None


# =======================================TAB THỐNG KÊ==============================================
def admin_years():
    ys = {date.today().year}
    for e in Enrollment.query.all():
        ys.add(e.registered_at.year)
    for i in Invoice.query.filter(Invoice.paid_date.isnot(None)).all():
        ys.add(i.paid_date.year)
    return sorted(ys, reverse=True)


def admin_calc_result(enrollment, columns, pass_score):
    """Trả về (điểm_tb, đạt?) - đạt? là None nếu chưa đủ điểm (giống cách tính của get_student_grades)."""
    total_w = sum(c.weight for c in columns)
    if not columns or total_w <= 0:
        return None, None
    vals = {s.score_column_id: s.value for s in enrollment.scores if s.value is not None}
    if any(c.id not in vals for c in columns):
        return None, None
    avg = round(sum(vals[c.id] * c.weight for c in columns) / total_w, 1)
    return avg, avg >= pass_score


def admin_stats(year, class_id=None):
    """ThongKe_Load / Nam_Change / Khoa_Change: tính toàn bộ số liệu của tab Thống kê."""
    today = date.today()
    pass_score = admin_pass_score()
    q = Classroom.query.filter_by(active=True)
    if class_id:
        q = q.filter_by(id=class_id)
    students, rows, all_done, all_ok, cols_cache = set(), [], 0, 0, {}
    for c in q.order_by(Classroom.id).all():
        cols = cols_cache.setdefault(c.term_id, ScoreColumn.query.filter_by(term_id=c.term_id).all())
        ens = [e for e in c.enrollments if e.registered_at.year == year]
        done = ok = 0
        for e in ens:
            students.add(e.student_id)
            _, passed = admin_calc_result(e, cols, pass_score)
            if passed is not None:
                done += 1
                ok += 1 if passed else 0
        rate = round(ok * 100 / done) if done else None
        rows.append({"name": c.name, "count": len(ens), "done": done, "rate": rate})
        all_done += done
        all_ok += ok
    max_count = max([r["count"] for r in rows] or [0]) or 1
    for r in rows:
        r["count_pct"] = round(r["count"] * 100 / max_count)
        r["rate_pct"] = r["rate"] or 0
        r["rate_class"] = ("fill-gray" if r["rate"] is None else "fill-green" if r["rate"] >= 80
                           else "fill-blue" if r["rate"] >= 70 else "fill-orange")

    last_month = today.month if year == today.year else 12
    rev = {m: 0 for m in range(1, 13)}
    for inv in Invoice.query.filter_by(status=InvoiceStatus.PAID).all():
        d = inv.paid_date
        if not d or d.year != year:
            continue
        if class_id and inv.enrollment.class_id != class_id:
            continue
        rev[d.month] += inv.amount
    max_rev = max([rev[m] for m in range(1, last_month + 1)] or [0]) or 1
    months = [{"label": "T%d" % m, "text": admin_fmt_million(rev[m]),
               "pct": round(rev[m] * 100 / max_rev)} for m in range(1, last_month + 1)]
    return {
        "total_students": len(students),
        "month": last_month,
        "month_revenue": admin_fmt_million(rev[last_month]) + "tr",
        "pass_rate": round(all_ok * 100 / all_done) if all_done else None,
        "classes": rows,
        "months": months,
    }


# ======================================TAB QUY ĐỊNH===============================================
def admin_rules_data():
    """QuyDinh_Load: giá trị đang áp dụng."""
    term = get_current_term()
    cols = ScoreColumn.query.filter_by(term_id=term.id) \
        .order_by(ScoreColumn.position, ScoreColumn.id).all() if term else []
    has_scores = {c.id: Score.query.filter(Score.score_column_id == c.id,
                                           Score.value.isnot(None)).count() > 0 for c in cols}
    levels = Level.query.filter_by(active=True).order_by(Level.id).all()
    return term, cols, has_scores, levels


def admin_set_setting(name, value, description=""):
    s = Setting.query.filter_by(name=name).first()
    if s is None:
        s = Setting(name=name, value=str(value), description=description)
        db.session.add(s)
    else:
        s.value = str(value)


def admin_save_rules(form):
    """LuuQuyDinh_Click. Trả về (ok, danh_sách_thông_báo)."""
    errors = []
    try:
        si_so = int(form.get("max_students", "").strip())
    except ValueError:
        si_so = None
    biggest = admin_biggest_class_size()
    if si_so is None or si_so <= 0:
        errors.append("Sĩ số tối đa phải là số nguyên dương.")
    elif si_so < biggest:
        errors.append("Sĩ số tối đa không được nhỏ hơn sĩ số lớp đang đông nhất (%d học viên)." % biggest)

    diem_dat = admin_to_float(form.get("pass_score"))
    if diem_dat is None or not 0 <= diem_dat <= 10:
        errors.append("Điểm trung bình tối thiểu để đạt phải là số từ 0 đến 10.")

    tuitions = {}
    for lv in Level.query.filter_by(active=True).all():
        raw = (form.get("tuition_%d" % lv.id) or "").replace(".", "").replace(",", "").strip()
        if not raw.isdigit():
            errors.append("Học phí cấp độ %s phải là số không âm." % lv.name)
        else:
            tuitions[lv.id] = int(raw)

    term_id = form.get("term_id", type=int)
    old_cols = ScoreColumn.query.filter_by(term_id=term_id).all() if term_id else []
    deleted = {int(x) for x in form.getlist("del_col") if x.isdigit()}
    keep = [c for c in old_cols if c.id not in deleted]
    new_names = [n.strip() for n in form.getlist("new_col") if n.strip()]
    all_names = [c.name for c in keep] + new_names
    if not all_names:
        errors.append("Kỳ học phải còn ít nhất một cột điểm.")
    if len({n.lower() for n in all_names}) != len(all_names):
        errors.append("Tên cột điểm bị trùng nhau.")
    if errors:
        return False, errors

    try:
        admin_set_setting("max_students", si_so, "Sĩ số tối đa mỗi lớp")
        admin_set_setting("pass_score", diem_dat, "Điểm trung bình tối thiểu để đạt")
        for lv in Level.query.filter_by(active=True).all():
            lv.tuition = tuitions[lv.id]                     # chỉ áp dụng cho đăng ký mới (hóa đơn cũ giữ nguyên)
        for c in old_cols:
            if c.id in deleted:
                Score.query.filter_by(score_column_id=c.id).delete()
                db.session.delete(c)
        pos = max([c.position or 0 for c in keep] or [0])
        for n in new_names:
            pos += 1
            db.session.add(ScoreColumn(term_id=term_id, name=n, weight=1.0, position=pos))
        db.session.commit()
        return True, ["Lưu quy định thành công. Học phí mới chỉ áp dụng cho các đăng ký sau."]
    except Exception:
        db.session.rollback()
        return False, ["Lỗi hệ thống khi lưu quy định, dữ liệu cũ được giữ nguyên."]


# ======================================TAB ĐĂNG KÝ HỘ===============================================
def admin_register_for_student(class_id, student_id=None, name="", email="", phone=""):
    """Đăng ký hộ tại trung tâm; dùng lại add_user + enroll_student của bạn bạn.
    Trả về (ok, thông_báo)."""
    classroom = db.session.get(Classroom, int(class_id)) if class_id else None
    if not classroom or not classroom.active:
        return False, "Vui lòng chọn lớp học hợp lệ."
    max_s = admin_max_students()
    if len(classroom.enrollments) >= max_s:
        goi_y = [c.name for c in Classroom.query.filter_by(level_id=classroom.level_id, active=True).all()
                 if c.id != classroom.id and len(c.enrollments) < max_s]
        msg = "Lớp %s đã đầy (%d/%d)." % (classroom.name, len(classroom.enrollments), max_s)
        return False, msg + (" Gợi ý lớp khác còn chỗ: " + ", ".join(goi_y) + "." if goi_y else "")
    if student_id:
        student = get_user_by_id(student_id)
        if not student:
            return False, "Không tìm thấy học viên."
    else:
        name, email, phone = (name or "").strip(), (email or "").strip().lower(), (phone or "").strip()
        if not name or not email:
            return False, "Vui lòng chọn học viên có sẵn hoặc nhập họ tên và email của học viên mới."
        if email_exists(email):
            return False, "Email này đã được đăng ký."
        if phone and phone_exists(phone):
            return False, "Số điện thoại này đã được đăng ký."
        try:
            student = add_user(name=name, username=email, password="123456", phone=phone or None, email=email)
        except Exception:
            return False, "Lỗi cơ sở dữ liệu, chưa tạo được học viên."
    ok, msg = enroll_student(student.id, classroom.id)
    if ok:
        msg = "Đăng ký hộ thành công cho %s vào lớp %s." % (student.name, classroom.name)
    return ok, msg


def admin_recent_enrollments(limit=6):
    return Enrollment.query.order_by(Enrollment.registered_at.desc()).limit(limit).all()
# Tran

