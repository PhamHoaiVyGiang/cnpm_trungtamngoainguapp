from flask import Flask, render_template

app = Flask(__name__)


@app.route("/")
def index():
    courses = [
        {"name": "Beginner", "price": "1.500.000đ", "image": "image/beginer.jpg"},
        {"name": "Intermediate", "price": "2.500.000đ", "image": "image/intermedica.jpg"},
        {"name": "IELTS", "price": "5.000.000đ", "image": "image/ielts.jpg"},

        {"name": "Advanced", "price": "6.000.000đ", "image": "image/advance.jpg"},
        {"name": "TOEIC", "price": "3.000.000đ", "image": "image/toiec.jpg"},
        {"name": "Communication", "price": "2.000.000đ", "image": "image/communication.jpg"},
    ]
    return render_template("index.html", courses=courses)


if __name__ == "__main__":
    app.run(debug=True, port=5001)