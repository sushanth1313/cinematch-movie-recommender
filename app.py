"""Flask web application for the multilingual movie recommendation system."""

import html
import re
import urllib.parse
import requests
from flask import Flask, Response, jsonify, redirect, render_template, request

from recommender import MovieRecommender

app = Flask(__name__)
recommender = MovieRecommender()
_poster_cache = {}


def _fetch_poster_url(title, year=""):
    """Fetch a real movie poster URL from IMDb suggestions or iTunes Search."""
    clean_title = re.sub(r"\s*\([^)]*\)\s*$", "", title).strip()
    cache_key = f"{clean_title.lower()}|{year}"
    if cache_key in _poster_cache:
        return _poster_cache[cache_key]

    headers = {"User-Agent": "Mozilla/5.0"}
    try:
        q = urllib.parse.quote(clean_title)
        resp = requests.get(
            f"https://v3.sg.media-imdb.com/suggestion/x/{q}.json",
            headers=headers,
            timeout=3.5,
        )
        if resp.ok:
            candidates = [
                d
                for d in resp.json().get("d", [])
                if d.get("i", {}).get("imageUrl") and d.get("qid") in ("movie", "tvMovie", None)
            ]
            if candidates:
                best = candidates[0]
                if year and year.isdigit():
                    target_year = int(year)
                    for item in candidates:
                        if item.get("y") == target_year:
                            best = item
                            break
                url = best["i"]["imageUrl"].replace("._V1_.jpg", "._V1_UX500_.jpg")
                _poster_cache[cache_key] = url
                return url
    except requests.RequestException:
        pass

    try:
        term = f"{clean_title} {year}".strip() if year else clean_title
        resp = requests.get(
            "https://itunes.apple.com/search",
            params={"term": term, "media": "movie", "limit": 1},
            timeout=2.5,
        )
        if resp.ok:
            results = resp.json().get("results", [])
            if results and results[0].get("artworkUrl100"):
                url = results[0]["artworkUrl100"].replace("100x100bb", "600x600bb")
                _poster_cache[cache_key] = url
                return url
    except requests.RequestException:
        pass

    _poster_cache[cache_key] = None
    return None


def _build_svg_poster(title, language="Movie", genre=""):
    """Generate a clean light-themed SVG poster fallback."""
    palettes = {
        "Kannada": ("#FEF3C7", "#FDE68A", "#92400E"),
        "Hindi": ("#FCE7F3", "#FBCFE8", "#9D174D"),
        "Malayalam": ("#DCFCE7", "#BBF7D0", "#166534"),
        "Tamil": ("#FFE4E6", "#FECDD3", "#9F1239"),
        "Telugu": ("#E0F2FE", "#BAE6FD", "#075985"),
        "English": ("#E0E7FF", "#C7D2FE", "#3730A3"),
    }
    bg1, bg2, accent = palettes.get(language, ("#F1F5F9", "#E2E8F0", "#334155"))

    safe_title = html.escape(title)
    words = safe_title.split()
    lines = []
    current = ""
    for word in words:
        if len(current) + len(word) + 1 <= 16:
            current = f"{current} {word}".strip()
        else:
            if current:
                lines.append(current)
            current = word
    if current:
        lines.append(current)
    lines = lines[:4]

    title_tspans = "".join(
        f'<tspan x="150" dy="{0 if i == 0 else 28}">{line}</tspan>'
        for i, line in enumerate(lines)
    )
    safe_lang = html.escape(language.upper())
    safe_genre = html.escape(genre)

    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" width="300" height="440" viewBox="0 0 300 440">
  <defs>
    <linearGradient id="g" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0%" stop-color="{bg1}"/>
      <stop offset="100%" stop-color="{bg2}"/>
    </linearGradient>
  </defs>
  <rect width="300" height="440" rx="16" fill="url(#g)"/>
  <circle cx="255" cy="55" r="70" fill="#ffffff" fill-opacity="0.35"/>
  <circle cx="45" cy="390" r="85" fill="#ffffff" fill-opacity="0.30"/>
  <rect x="24" y="24" width="110" height="28" rx="14" fill="#ffffff" fill-opacity="0.85"/>
  <text x="79" y="43" text-anchor="middle" font-family="system-ui, -apple-system, sans-serif" font-size="11" font-weight="700" fill="{accent}">{safe_lang}</text>
  <text x="150" y="205" text-anchor="middle" font-family="system-ui, -apple-system, sans-serif" font-size="22" font-weight="800" fill="#0F172A">{title_tspans}</text>
  <text x="150" y="395" text-anchor="middle" font-family="system-ui, -apple-system, sans-serif" font-size="13" font-weight="600" fill="{accent}">{safe_genre}</text>
</svg>"""
    return svg


@app.route("/")
def index():
    return render_template("index.html", featured=recommender.get_featured())


@app.route("/api/movies")
def api_movies():
    query = request.args.get("q", "")
    language = request.args.get("lang", "All")
    return jsonify(recommender.search_movies(query=query, language=language, limit=25))


@app.route("/api/recommend")
def api_recommend():
    title = request.args.get("title", "").strip()
    language = request.args.get("lang", "All")
    if not title:
        return jsonify({"error": "Please enter a movie title."}), 400

    selected, recommendations = recommender.recommend(title, language=language, top_n=24)
    if selected is None:
        return jsonify({"error": f'Movie "{title}" not found. Try selecting one from suggestions.'}), 404

    return jsonify({"selected": selected, "recommendations": recommendations})


@app.route("/api/poster")
def api_poster():
    title = request.args.get("title", "Movie")
    year = request.args.get("year", "")
    language = request.args.get("lang", "Movie")
    genre = request.args.get("genre", "")

    poster_url = _fetch_poster_url(title, year)
    if poster_url:
        return redirect(poster_url, code=302)

    svg = _build_svg_poster(title, language=language, genre=genre)
    return Response(svg, mimetype="image/svg+xml")


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=False)
