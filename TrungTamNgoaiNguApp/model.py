import hashlib
import os
from datetime import datetime, date
from enum import Enum as UserEnum
from urllib.parse import quote

import pymysql
from flask import Flask
from flask_login import LoginManager, UserMixin
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy import (Column, Integer, String, Float, Boolean, Date, DateTime,
                        ForeignKey, Enum, UniqueConstraint)
from sqlalchemy.orm import relationship, backref

# ===== CẤU HÌNH MYSQL  =====
DB_HOST = os.getenv("DB_HOST", "localhost")
DB_PORT = int(os.getenv("DB_PORT", 3306))
DB_USER = os.getenv("DB_USER", "root")
DB_PASSWORD = os.getenv("DB_PASSWORD", "root")
DB_NAME = os.getenv("DB_NAME", "projectdb")

app = Flask(__name__)
app.secret_key = "doi-chuoi-bi-mat-nay"
app.config["SQLALCHEMY_DATABASE_URI"] = (
    f"mysql+pymysql://{DB_USER}:{quote(DB_PASSWORD)}@{DB_HOST}:{DB_PORT}/{DB_NAME}?charset=utf8mb4")
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False

db = SQLAlchemy(app)
login_manager = LoginManager(app)


# ===================== ENUM =====================
class RoleEnum(UserEnum):
    STUDENT = 1
    TEACHER = 2
    ADMIN = 3


class InvoiceStatus(UserEnum):
    UNPAID = 1
    PAID = 2


# ===================== CÁC BẢNG =====================
class Base(db.Model):
    __abstract__ = True
    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String(250), nullable=False)
    active = Column(Boolean, default=True)

    def __str__(self):
        return self.name


# Lưu thông tin tài khoản của toàn bộ người dùng trong hệ thống
class User(Base, UserMixin):
    """Học viên, giáo viên, admin (phân biệt bằng role). name = họ tên."""
    __tablename__ = "users"
    username = Column(String(120), nullable=False, unique=True)  # học viên: username = email
    password = Column(String(100), nullable=False)  # lưu mã md5
    phone = Column(String(15), unique=True)
    email = Column(String(120), unique=True)
    role = Column(Enum(RoleEnum), default=RoleEnum.STUDENT, nullable=False)
    created_at = Column(DateTime, default=datetime.now)


# Quản lý các cấp độ đào tạo và mức học phí tương ứng.
class Level(Base):
    """Cấp độ + học phí (admin đổi ở tab Quy định)."""
    __tablename__ = "levels"
    name = Column(String(50), nullable=False, unique=True)
    tuition = Column(Integer, nullable=False, default=0)


# Quản lý các học kỳ / khóa tuyển sinh theo thời gian
class Term(Base):
    """Kỳ học."""
    __tablename__ = "terms"
    start_date = Column(Date)
    end_date = Column(Date)
    is_current = Column(Boolean, default=False)


# Định nghĩa cấu trúc các cột điểm của từng học kỳ.
class ScoreColumn(Base):
    """Các cột điểm của từng kỳ (số lượng thay đổi được)."""
    __tablename__ = "score_columns"
    term_id = Column(Integer, ForeignKey(Term.id), nullable=False)
    weight = Column(Float, default=1.0)
    position = Column(Integer, default=0)
    term = relationship("Term", backref="score_columns")
    __table_args__ = (UniqueConstraint("term_id", "name"),)


# Lưu danh sách các lớp học / khóa học được mở tại trung tâm.
class Classroom(Base):
    """Lớp / khóa học."""
    __tablename__ = "classes"
    level_id = Column(Integer, ForeignKey(Level.id), nullable=False)
    teacher_id = Column(Integer, ForeignKey(User.id), nullable=False)
    term_id = Column(Integer, ForeignKey(Term.id), nullable=False)
    image = Column(String(300))
    created_at = Column(DateTime, default=datetime.now)
    level = relationship("Level", backref="classes")
    teacher = relationship("User", backref="teaching_classes")
    term = relationship("Term", backref="classes")


# Lưu các tham số quy định chung của trung tâm.
class Setting(Base):
    """Quy định chung: max_students, pass_score..."""
    __tablename__ = "settings"
    name = Column(String(50), nullable=False, unique=True)
    value = Column(String(255), nullable=False)
    description = Column(String(255))


# Lưu lịch sử đăng ký lớp học của từng học viên (bảng trung gian giữa users và classes).
class Enrollment(db.Model):
    """Học viên đăng ký lớp."""
    __tablename__ = "enrollments"
    id = Column(Integer, primary_key=True, autoincrement=True)
    student_id = Column(Integer, ForeignKey(User.id), nullable=False)
    class_id = Column(Integer, ForeignKey(Classroom.id), nullable=False)
    registered_at = Column(DateTime, default=datetime.now)
    student = relationship("User", backref="enrollments")
    classroom = relationship("Classroom", backref="enrollments")
    __table_args__ = (UniqueConstraint("student_id", "class_id"),)


# Lưu điểm số chi tiết của từng học viên.
class Score(db.Model):
    """Điểm: mỗi cột điểm của mỗi lượt đăng ký là một dòng."""
    __tablename__ = "scores"
    id = Column(Integer, primary_key=True, autoincrement=True)
    enrollment_id = Column(Integer, ForeignKey(Enrollment.id), nullable=False)
    score_column_id = Column(Integer, ForeignKey(ScoreColumn.id), nullable=False)
    value = Column(Float)
    enrollment = relationship("Enrollment",
                              backref=backref("scores", cascade="all, delete-orphan"))
    column = relationship("ScoreColumn")
    __table_args__ = (UniqueConstraint("enrollment_id", "score_column_id"),)


# Quản lý dữ liệu điểm danh theo từng buổi học.
class Attendance(db.Model):
    """Điểm danh theo buổi."""
    __tablename__ = "attendance"
    id = Column(Integer, primary_key=True, autoincrement=True)
    enrollment_id = Column(Integer, ForeignKey(Enrollment.id), nullable=False)
    date = Column(Date, nullable=False)
    present = Column(Boolean, default=True, nullable=False)
    enrollment = relationship("Enrollment",
                              backref=backref("attendances", cascade="all, delete-orphan"))
    __table_args__ = (UniqueConstraint("enrollment_id", "date"),)


# Quản lý hóa đơn thu học phí.
class Invoice(db.Model):
    """Hóa đơn học phí (mỗi lượt đăng ký một hóa đơn)."""
    __tablename__ = "invoices"
    id = Column(Integer, primary_key=True, autoincrement=True)
    enrollment_id = Column(Integer, ForeignKey(Enrollment.id), nullable=False, unique=True)
    amount = Column(Integer, nullable=False)
    paid_date = Column(Date)
    status = Column(Enum(InvoiceStatus), default=InvoiceStatus.UNPAID, nullable=False)
    created_at = Column(DateTime, default=datetime.now)
    enrollment = relationship("Enrollment", backref=backref("invoice", uselist=False))

    @property
    def code(self):
        return f"HD{self.id:02d}"


# ===================== TẠO CSDL + DỮ LIỆU MẪU =====================
def _md5(password):
    return hashlib.md5(password.encode("utf-8")).hexdigest()


def create_database_if_not_exists():
    conn = pymysql.connect(host=DB_HOST, port=DB_PORT, user=DB_USER, password=DB_PASSWORD)
    try:
        with conn.cursor() as cur:
            cur.execute(f"CREATE DATABASE IF NOT EXISTS `{DB_NAME}` "
                        f"CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci")
        conn.commit()
    finally:
        conn.close()


def seed_data():
    # 1. Cấp độ và học phí
    if Level.query.count() == 0:
        db.session.add_all([Level(name="Beginner", tuition=1500000),
                            Level(name="Intermediate", tuition=2500000),
                            Level(name="Advanced", tuition=4000000)])

    # 2. Quy định
    for name, value, desc in [("max_students", "25", "Sĩ số tối đa mỗi lớp"),
                              ("pass_score", "5.0", "Điểm trung bình tối thiểu để đạt")]:
        if Setting.query.filter_by(name=name).first() is None:
            db.session.add(Setting(name=name, value=value, description=desc))

    # 3. Kỳ học và các cột điểm
    if Term.query.count() == 0:
        term = Term(name="Kỳ 1 - 2026", start_date=date(2026, 9, 1),
                    end_date=date(2027, 1, 31), is_current=True)
        db.session.add(term)
        db.session.flush()
        for i, n in enumerate(["Giữa kỳ", "Cuối kỳ", "Chuyên cần"], start=1):
            db.session.add(ScoreColumn(term_id=term.id, name=n, weight=1.0, position=i))

    # 4. Tài khoản mẫu (mật khẩu băm md5)
    staff = [("Quản trị viên", "admin", "admin123", "admin@trungtam.vn", RoleEnum.ADMIN),
             ("Cô Lan", "gv01", "123456", "gv01@trungtam.vn", RoleEnum.TEACHER),
             ("Thầy Minh", "gv02", "123456", "gv02@trungtam.vn", RoleEnum.TEACHER),
             ("Cô Hoa", "gv03", "123456", "gv03@trungtam.vn", RoleEnum.TEACHER)]
    for name, username, pw, email, role in staff:
        if User.query.filter_by(username=username).first() is None:
            db.session.add(User(name=name, username=username, password=_md5(pw),
                                email=email, role=role))
    db.session.commit()

    # 5. Lớp mẫu (ảnh lấy trong static/image)
    if Classroom.query.count() == 0:
        levels = {l.name: l for l in Level.query.all()}
        teachers = {u.username: u for u in User.query.filter_by(role=RoleEnum.TEACHER)}
        term = Term.query.filter_by(is_current=True).first()
        for name, level, gv, img in [
            ("English A1", "Beginner", "gv01", "image/beginer.jpg"),
            ("English B1", "Intermediate", "gv02", "image/intermedica.jpg"),
            ("IELTS 6.5", "Advanced", "gv01", "image/ielts.jpg"),
            ("English C1", "Advanced", "gv03", "image/advance.jpg"),
            ("TOEIC", "Intermediate", "gv02", "image/toiec.jpg"),
            ("Communication", "Beginner", "gv03", "image/communication.jpg"),
        ]:
            db.session.add(Classroom(name=name, level_id=levels[level].id,
                                     teacher_id=teachers[gv].id, term_id=term.id, image=img))
        db.session.commit()


def init_db():
    create_database_if_not_exists()
    with app.app_context():
        db.create_all()
        seed_data()


if __name__ == "__main__":
    init_db()
    print("Đã tạo CSDL, các bảng và dữ liệu mẫu thành công!")
