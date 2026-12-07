from flask import Flask, render_template, request

from main import get_news


app = Flask(__name__)


@app.route("/", methods=["GET", "POST"])
def index():
    keyword = "AI"
    language = "en"
    limit = 10
    analysis = None
    error = None

    if request.method == "POST":
        keyword = request.form.get("keyword", "").strip()
        language = request.form.get("language", "en")
        limit = max(1, min(30, int(request.form.get("limit", "10"))))

        if not keyword:
            error = "Wpisz frazę, której chcesz poszukiwać."
        else:
            try:
                analysis = get_news(keyword, limit=limit, language=language)
            except Exception as exc:
                error = f"Nie udało się pobrać lub przeanalizować danych: {exc}"

    return render_template(
        "index.html",
        keyword=keyword,
        language=language,
        limit=limit,
        analysis=analysis,
        error=error,
    )


@app.get("/health")
def health():
    return {"status": "ok"}


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000)
