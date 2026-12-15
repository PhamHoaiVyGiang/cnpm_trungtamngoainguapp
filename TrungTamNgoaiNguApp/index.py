import re
from datetime import timedelta, datetime, date
from functools import wraps
from flask import render_template, request, redirect, url_for, flash, abort, Response  #Tran them Response
from flask_login import login_user, logout_user, current_user
import dao
from model import app, login_manager, init_db, RoleEnum, db, User, Term, Classroom, Enrollment  #Tran them db, User, Term, Classroom, Enrollment

# Tran
import io
import csv
from flask_admin import Admin, AdminIndexView
from flask_admin.contrib.sqla import ModelView
from flask_admin.menu import MenuLink
# Tran

init_db()  # tự tạo database, bảng và dữ liệu mẫu
login_manager.login_view = "login"

EMAIL_RE = re.compile(r"^[\w.+-]+@[\w-]+(\.[\w-]+)+$")
PHONE_RE = re.compile(r"^0\d{9}$")
ROLE_HOME = {RoleEnum.STUDENT: "student_home",
             RoleEnum.TEACHER: "teacher_home",
             RoleEnum.ADMIN: "admin_home"}


def role_required(*roles):
    def decorator(f):
        @wraps(f)
        def wrapper(*args, **kwargs):
            if not current_user.is_authenticated:
                return redirect(url_for("login"))
            if current_user.role not in roles:
                abort(403)
            return f(*args, **kwargs)

        return wrapper

    return decorator


@login_manager.user_loader
def load_user(user_id):
    return dao.get_user_by_id(user_id)


@app.route("/")
def index():
    if current_user.is_authenticated:
        return redirect(url_for(ROLE_HOME[current_user.role]))

    courses = [
        {"name": "Beginner", "price": "1.500.000đ", "image": "image/beginer.jpg"},
        {"name": "Intermediate", "price": "2.500.000đ", "image": "image/intermedica.jpg"},
        {"name": "IELTS", "price": "5.000.000đ", "image": "image/ielts.jpg"},

        {"name": "Advanced", "price": "6.000.000đ", "image": "image/advance.jpg"},
        {"name": "TOEIC", "price": "3.000.000đ", "image": "image/toiec.jpg"},
        {"name": "Communication", "price": "2.000.000đ", "image": "image/communication.jpg"},
    ]
    return render_template("index.html", courses=courses)


@app.route("/login", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated:
        return redirect(url_for(ROLE_HOME[current_user.role]))

    if request.method == "POST":
        username = request.form.get("username", "").strip().lower()
        password = request.form.get("password", "")
        remember = request.form.get("remember") == "on"

        if not username or not password:
            flash("Vui lòng nhập đầy đủ thông tin", "danger")
            return render_template("login.html", username=username)

        user = dao.auth_user(username, password)
        if user is None:
            flash("Sai tên đăng nhập hoặc mật khẩu", "danger")
            return render_template("login.html", username=username)

        login_user(user, remember=remember, duration=timedelta(days=7))
        return redirect(url_for(ROLE_HOME[user.role]))

    return render_template("login.html")


@app.route("/register", methods=["GET", "POST"])
def register():
    if current_user.is_authenticated:
        return redirect(url_for(ROLE_HOME[current_user.role]))

    errors, form = {}, {}
    if request.method == "POST":
        form = {k: request.form.get(k, "").strip() for k in ("full_name", "phone", "email")}
        email = form["email"].lower()
        password = request.form.get("password", "")
        confirm = request.form.get("confirm", "")

        if not form["full_name"]:
            errors["full_name"] = "Vui lòng nhập họ tên!"
        if not PHONE_RE.match(form["phone"]):
            errors["phone"] = "Số điện thoại gồm 10 chữ số, bắt đầu bằng 0!"
        elif dao.phone_exists(form["phone"]):
            errors["phone"] = "Số điện thoại đã được đăng ký."
        if not EMAIL_RE.match(email):
            errors["email"] = "Email không đúng định dạng"
        elif dao.email_exists(email):
            errors["email"] = "Email đã được đăng ký"
        if len(password) < 6:
            errors["password"] = "Mật khẩu tối thiểu 6 ký tự"
        if confirm != password:
            errors["confirm"] = "Mật khẩu nhập lại không khớp"

        if not errors:
            try:
                dao.add_user(name=form["full_name"], username=email, password=password,
                             phone=form["phone"], email=email)
                flash("Đăng ký thành công! Hãy đăng nhập.", "success")
                return redirect(url_for("login"))
            except Exception:
                flash("Có lỗi xảy ra, vui lòng thử lại", "danger")

    return render_template("register.html", errors=errors, form=form)


@app.route("/forgot-password", methods=["GET", "POST"])
def forgot_password():
    if current_user.is_authenticated:
        return redirect(url_for(ROLE_HOME[current_user.role]))

    errors, form = {}, {}
    if request.method == "POST":
        form = {
            "email": request.form.get("email", "").strip().lower(),
            "phone": request.form.get("phone", "").strip()
        }
        new_password = request.form.get("new_password", "")
        confirm = request.form.get("confirm", "")

        if not EMAIL_RE.match(form["email"]):
            errors["email"] = "Email không đúng định dạng"
        if not PHONE_RE.match(form["phone"]):
            errors["phone"] = "Số điện thoại gồm 10 chữ số, bắt đầu bằng 0!"
        if len(new_password) < 6:
            errors["new_password"] = "Mật khẩu mới tối thiểu 6 ký tự"
        if confirm != new_password:
            errors["confirm"] = "Mật khẩu nhập lại không khớp"

        if not errors:
            user = dao.get_user_by_email_and_phone(form["email"], form["phone"])
            if user is None:
                flash("Email hoặc số điện thoại không khớp với tài khoản nào!", "danger")
            else:
                dao.update_password(user, new_password)
                flash("Đổi mật khẩu thành công! Hãy đăng nhập với mật khẩu mới.", "success")
                return redirect(url_for("login"))

    return render_template("forgot_password.html", errors=errors, form=form)


@app.route("/logout")
def logout():
    logout_user()
    return redirect(url_for("index"))


# ----- Trang tạm cho từng vai trò (sẽ thay bằng giao diện thật sau) -----
@app.route("/student")
@role_required(RoleEnum.STUDENT)
def student_home():
    active_tab = request.args.get("tab", "courses")  # courses | my-courses | grades
    keyword = request.args.get("q", "").strip()
    level_id = request.args.get("level_id", "")

    # Tab 1: Khóa học
    levels = dao.get_all_levels()
    classes = dao.get_open_classes(keyword=keyword, level_id=level_id if level_id else None)
    max_students = int(dao.get_setting("max_students", 25))
    enrolled_class_ids = {e.class_id for e in current_user.enrollments}

    # Tab 2: Khóa của tôi
    my_enrollments = dao.get_student_enrollments(current_user.id)
    total_enrolled = len(my_enrollments)
    paid_count = sum(1 for e in my_enrollments if e.invoice and e.invoice.status.name == "PAID")
    unpaid_count = total_enrolled - paid_count

    # Tab 3: Điểm
    terms = dao.get_all_terms()
    current_term = dao.get_current_term()
    selected_term_id = request.args.get("term_id", type=int) or (current_term.id if current_term else None)
    score_columns, grade_list, pass_score = dao.get_student_grades(current_user.id, selected_term_id)

    return render_template(
        "student.html",
        active_tab=active_tab,
        keyword=keyword,
        selected_level=str(level_id),
        levels=levels,
        classes=classes,
        max_students=max_students,
        enrolled_class_ids=enrolled_class_ids,
        my_enrollments=my_enrollments,
        total_enrolled=total_enrolled,
        paid_count=paid_count,
        unpaid_count=unpaid_count,
        terms=terms,
        selected_term_id=selected_term_id,
        grade_list=grade_list
    )


@app.route("/student/enroll", methods=["POST"])
@role_required(RoleEnum.STUDENT)
def student_enroll():
    class_id = request.form.get("class_id")
    ok, msg = dao.enroll_student(current_user.id, class_id)
    flash(msg, "success" if ok else "danger")
    return redirect(url_for("student_home", tab="my-courses" if ok else "courses"))


@app.route("/teacher")
@role_required(RoleEnum.TEACHER)
def teacher_home():
    active_tab = request.args.get("tab", "grades")
    ds_lop = dao.get_classes_by_teacher(current_user.id)
    ds_ky = dao.get_all_terms()
    max_si_so = int(dao.get_setting("max_students", 25))

    lop_id = request.args.get("lop_id", type=int)
    ky_id = request.args.get("ky_id", type=int)

    selected_lop = next((l for l in ds_lop if l.id == lop_id), ds_lop[0] if ds_lop else None)
    selected_ky = next((k for k in ds_ky if k.id == ky_id), ds_ky[0] if ds_ky else None)

    ds_hoc_vien = dao.get_students_in_class(selected_lop.id) if selected_lop else []
    ds_cot_diem = dao.get_score_columns(selected_ky.id if selected_ky else None)
    bang_diem = dao.get_class_scores(selected_lop.id, selected_ky.id if selected_ky else None) if selected_lop else {}

    ds_buoi = dao.get_attendance_sessions(selected_lop.id) if selected_lop else []
    default_ngay = ds_buoi[0]["ngay"] if ds_buoi else date.today().isoformat()
    selected_ngay_str = request.args.get("ngay") or default_ngay
    selected_ngay = datetime.strptime(selected_ngay_str, "%Y-%m-%d").date()

    buoi_obj = next((b for b in ds_buoi if b["ngay"] == selected_ngay_str), None)
    selected_buoi_label = buoi_obj["nhan"].lower() if buoi_obj else selected_ngay.strftime("%d/%m/%Y")
    trang_thai_diem_danh = dao.get_attendance_by_date(selected_lop.id, selected_ngay) if selected_lop else {}

    return render_template(
        "teacher.html",
        active_tab=active_tab,
        ds_lop=ds_lop,
        ds_ky=ds_ky,
        max_si_so=max_si_so,
        selected_lop=selected_lop,
        selected_ky=selected_ky,
        ds_hoc_vien=ds_hoc_vien,
        ds_cot_diem=ds_cot_diem,
        bang_diem=bang_diem,
        ds_buoi=ds_buoi,
        selected_ngay=selected_ngay_str,
        selected_buoi_label=selected_buoi_label,
        trang_thai_diem_danh=trang_thai_diem_danh
    )


@app.route("/teacher/grades", methods=["POST"])
@role_required(RoleEnum.TEACHER)
def save_grades():
    lop_id = request.form.get("lop_id", type=int)
    ky_id = request.form.get("ky_id", type=int)
    try:
        dao.save_class_scores(lop_id, ky_id, request.form)
        flash("Lưu điểm thành công", "success")
    except ValueError as e:
        flash(str(e), "danger")
    except Exception:
        flash("Lỗi hệ thống khi lưu điểm!", "danger")
    return redirect(url_for("teacher_home", tab="grades", lop_id=lop_id, ky_id=ky_id))


@app.route("/teacher/attendance", methods=["POST"])
@role_required(RoleEnum.TEACHER)
def save_attendance():
    lop_id = request.form.get("lop_id", type=int)
    ky_id = request.form.get("ky_id", type=int)
    ngay_str = request.form.get("ngay_diem_danh") or date.today().isoformat()
    ngay_dd = datetime.strptime(ngay_str, "%Y-%m-%d").date()
    try:
        dao.save_class_attendance(lop_id, ngay_dd, request.form)
        flash("Lưu điểm danh thành công", "success")
    except Exception:
        flash("Lỗi hệ thống khi lưu điểm danh!", "danger")
    return redirect(url_for("teacher_home", tab="attendance", lop_id=lop_id, ky_id=ky_id, ngay=ngay_str))


@app.route("/admin")
@role_required(RoleEnum.ADMIN)
def admin_home():
    return render_template("admin.html", title="Trang quản trị viên") #doi ten placeholder thanh admin


@app.errorhandler(403)
def forbidden(e):
    return "Bạn không có quyền truy cập trang này", 403


@app.route("/about")
def about():
    stats = dao.get_about_stats()
    return render_template("about.html", stats=stats)





    # Tran

# =======================================TRANG QUẢN TRỊ VIÊN==============================================
@role_required(RoleEnum.ADMIN)
def admin_page():
    active_tab = request.args.get("tab", "invoices")
    if active_tab not in ("invoices", "stats", "rules", "register"):
        active_tab = "invoices"

    # --- Tab Hóa đơn---
    students, student_courses = dao.admin_invoice_form_data()
    invoices = dao.admin_get_invoices()

    # --- Tab Thống kê---
    years = dao.admin_years()
    year = request.args.get("year", type=int) or years[0]
    class_id = request.args.get("class_id", type=int)
    stats = dao.admin_stats(year, class_id)

    # --- Tab Quy định---
    term, term_columns, col_has_scores, levels = dao.admin_rules_data()

    return render_template(
        "admin.html", active_tab=active_tab,
        students=students, student_courses=student_courses, invoices=invoices,
        selected_invoice_id=request.args.get("selected", type=int),
        years=years, selected_year=year, selected_class_id=class_id, stats=stats,
        all_classes=Classroom.query.filter_by(active=True).order_by(Classroom.id).all(),
        term=term, term_columns=term_columns, col_has_scores=col_has_scores, levels=levels,
        max_students=dao.admin_max_students(), pass_score=dao.admin_pass_score(),
        biggest_class=dao.admin_biggest_class_size(),
        all_students=User.query.filter_by(role=RoleEnum.STUDENT).order_by(User.name).all(),
        recent_enrollments=dao.admin_recent_enrollments())


app.view_functions["admin_home"] = admin_page


# ---------- Tab Hóa đơn----------
@app.route("/admin/invoice", methods=["POST"])
@role_required(RoleEnum.ADMIN)
def admin_save_invoice():
    ok, msg, inv = dao.admin_save_invoice(request.form)
    flash(msg, "success" if ok else "danger")
    return redirect(url_for("admin_home", tab="invoices", selected=inv.id if inv else None))


# ---------- Tab Quy định----------
@app.route("/admin/rules", methods=["POST"])
@role_required(RoleEnum.ADMIN)
def admin_save_rules():
    ok, messages = dao.admin_save_rules(request.form)
    for m in messages:
        flash(m, "success" if ok else "danger")
    return redirect(url_for("admin_home", tab="rules"))


# ---------- Tab Đăng ký hộ ----------
@app.route("/admin/enroll", methods=["POST"])
@role_required(RoleEnum.ADMIN)
def admin_enroll_for_student():
    ok, msg = dao.admin_register_for_student(
        request.form.get("class_id", type=int), request.form.get("student_id", type=int),
        request.form.get("name"), request.form.get("email"), request.form.get("phone"))
    flash(msg, "success" if ok else "danger")
    return redirect(url_for("admin_home", tab="register"))


# ---------- Tab Thống kê ----------
@app.route("/admin/export")
@role_required(RoleEnum.ADMIN)
def admin_export_stats():
    year = request.args.get("year", type=int) or date.today().year
    stats = dao.admin_stats(year, request.args.get("class_id", type=int))
    rows = [["THỐNG KÊ NĂM %d" % year], [],
            ["Học viên", stats["total_students"]],
            ["Doanh thu tháng %d (triệu đồng)" % stats["month"], stats["month_revenue"].replace("tr", "")],
            ["Tỷ lệ đạt chung (%)", stats["pass_rate"] if stats["pass_rate"] is not None else ""], [],
            ["Khóa học", "Số học viên", "Tỷ lệ đạt (%)"]]
    rows += [[c["name"], c["count"], c["rate"] if c["rate"] is not None else ""] for c in stats["classes"]]
    rows += [[], ["Tháng", "Doanh thu (triệu đồng)"]] + [[m["label"], m["text"]] for m in stats["months"]]
    try:                                       # có openpyxl -> xuất file Excel .xlsx
        from openpyxl import Workbook
        wb = Workbook()
        ws = wb.active
        ws.title = "Thống kê"
        for r in rows:
            ws.append(r)
        buf = io.BytesIO()
        wb.save(buf)
        return Response(buf.getvalue(),
                        mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                        headers={"Content-Disposition": "attachment; filename=thong_ke_%d.xlsx" % year})
    except ImportError:                        # chưa cài openpyxl -> xuất .csv (Excel mở được)
        buf = io.StringIO()
        csv.writer(buf).writerows(rows)
        return Response("\ufeff" + buf.getvalue(), mimetype="text/csv",
                        headers={"Content-Disposition": "attachment; filename=thong_ke_%d.csv" % year})


# =======================quản lý dữ liệu/kỳ học, lớp/khóa học, lượt đăng ký, người dùng=======================
class AdminAccess:
    """Chỉ cho tài khoản quản trị viên đã đăng nhập (đăng nhập ở trang /login có sẵn)."""
    def is_accessible(self):
        return current_user.is_authenticated and current_user.role == RoleEnum.ADMIN

    def inaccessible_callback(self, name, **kwargs):
        flash("Vui lòng đăng nhập bằng tài khoản quản trị viên.", "danger")
        return redirect(url_for("login"))


class AdministratorIndexView(AdminAccess, AdminIndexView):
    pass


class AdminModelView(AdminAccess, ModelView):
    can_delete = False


class AdminTermView(AdminModelView):
    column_list = ("name", "start_date", "end_date", "is_current")
    form_columns = ("name", "start_date", "end_date", "is_current")
    column_labels = {"name": "Kỳ học", "start_date": "Bắt đầu", "end_date": "Kết thúc",
                     "is_current": "Kỳ hiện tại"}


class AdminClassroomView(AdminModelView):
    column_list = ("name", "level", "teacher", "term", "active")
    form_columns = ("name", "level", "teacher", "term", "image", "active")
    column_labels = {"name": "Tên lớp/khóa", "level": "Cấp độ", "teacher": "Giáo viên",
                     "term": "Kỳ học", "image": "Ảnh (vd image/beginer.jpg)", "active": "Đang mở"}
    form_args = dict(teacher=dict(query_factory=lambda: User.query.filter_by(role=RoleEnum.TEACHER)))


class AdminEnrollmentView(AdminModelView):                  # chỉ xem
    column_list = ("student", "classroom", "registered_at")
    column_labels = {"student": "Học viên", "classroom": "Lớp/khóa", "registered_at": "Ngày đăng ký"}
    can_create = can_edit = False


class AdminUserView(AdminModelView):                        # chỉ xem
    column_list = ("name", "username", "email", "phone", "role", "active")
    column_labels = {"name": "Họ tên", "username": "Tài khoản", "email": "Email",
                     "phone": "SĐT", "role": "Vai trò", "active": "Hoạt động"}
    can_create = can_edit = False


administrator = Admin(app, name="Quản lý dữ liệu", url="/quan-tri",
                      index_view=AdministratorIndexView(name="Trang chủ", url="/quan-tri"))
administrator.add_view(AdminTermView(Term, db, name="Kỳ học", endpoint="admin_term"))
administrator.add_view(AdminClassroomView(Classroom, db, name="Lớp / khóa học", endpoint="admin_class"))
administrator.add_view(AdminEnrollmentView(Enrollment, db, name="Lượt đăng ký", endpoint="admin_enroll"))
administrator.add_view(AdminUserView(User, db, name="Người dùng", endpoint="admin_user"))
administrator.add_link(MenuLink(name="Về trang quản trị viên", url="/admin"))
administrator.add_link(MenuLink(name="Đăng xuất", url="/logout"))

# Tran





if __name__ == "__main__":
    app.run(debug=True, port=5001)