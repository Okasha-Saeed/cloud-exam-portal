from flask import Flask

app = Flask(__name__)


@app.route("/")
def home():
    return "<h1>Cloud Exam Portal</h1><p>The app is running.</p>"


@app.route("/health")
def health():
    return "OK"


if __name__ == "__main__":
    app.run(debug=True)
