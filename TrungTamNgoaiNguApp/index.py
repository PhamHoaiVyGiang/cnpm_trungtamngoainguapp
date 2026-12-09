import re
from datetime import timedelta
from functools import wraps
from flask import render_template, request, redirect, url_for, flash, abort
from flask_login import login_user, logout_user, current_user
import dao
from model import app, login_manager, init_db, RoleEnum

init_db()                                   # tự tạo database, bảng và dữ liệu mẫu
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
    return render_template("placeholder.html", title="Trang giáo viên")


@app.route("/admin")
@role_required(RoleEnum.ADMIN)
def admin_home():
    return render_template("placeholder.html", title="Trang quản trị viên")


@app.errorhandler(403)
def forbidden(e):
    return "Bạn không có quyền truy cập trang này", 403

@app.route("/about")
def about():
    stats = dao.get_about_stats()
    return render_template("about.html", stats=stats)


if __name__ == "__main__":
    app.run(debug=True, port=5001)