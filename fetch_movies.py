"""Fetch 1,000 real movies per language (Kannada, Hindi, Malayalam, Tamil, Telugu) from Wikidata."""

import json
import os
import re
import time
import requests

LANGUAGES = {
    "Kannada": "Q33673",
    "Hindi": "Q1568",
    "Malayalam": "Q36236",
    "Tamil": "Q5885",
    "Telugu": "Q8097",
}

SPARQL_URL = "https://query.wikidata.org/sparql"
HEADERS = {"User-Agent": "CineMatchRecommender/1.0 (https://github.com/sushanth1313/cinematch-movie-recommender)"}


def fetch_language_movies(lang_name, qid, target=1000):
    """Query Wikidata for up to `target` films in `lang_name`."""
    # Step 1: get distinct film IDs + labels + years + descriptions fast (no heavy GROUP_CONCAT)
    query = f"""
SELECT DISTINCT ?film ?filmLabel ?desc ?year WHERE {{
  ?film wdt:P31 wd:Q11424 ;
        wdt:P364 wd:{qid} .
  ?film rdfs:label ?filmLabel .
  FILTER(LANG(?filmLabel) = "en")
  OPTIONAL {{ ?film wdt:P577 ?date . BIND(YEAR(?date) AS ?year) }}
  OPTIONAL {{ ?film schema:description ?desc . FILTER(LANG(?desc) = "en") }}
}}
LIMIT {target * 2}
"""
    resp = requests.get(
        SPARQL_URL,
        params={"query": query, "format": "json"},
        headers=HEADERS,
        timeout=60,
    )
    resp.raise_for_status()
    bindings = resp.json()["results"]["bindings"]

    seen_titles = set()
    movies = []
    for row in bindings:
        title = row.get("filmLabel", {}).get("value", "").strip()
        if not title or re.fullmatch(r"Q\d+", title):
            continue
        key = title.lower()
        if key in seen_titles:
            continue
        seen_titles.add(key)

        year_val = row.get("year", {}).get("value", "")
        year = str(year_val)[:4] if year_val else ""
        desc = row.get("desc", {}).get("value", "").strip()
        if not desc:
            desc = f"{lang_name} feature film" + (f" released in {year}." if year else ".")

        film_uri = row["film"]["value"]
        qid_num = film_uri.rsplit("/", 1)[-1]

        movies.append(
            {
                "movie_id": qid_num,
                "title": title,
                "language": lang_name,
                "release_date": f"{year}-01-01" if year.isdigit() else "",
                "genres": [lang_name, "Drama"],
                "keywords": [lang_name.lower(), "indian cinema", "feature film"],
                "cast": [],
                "crew": [],
                "overview": desc,
            }
        )
        if len(movies) >= target:
            break

    return movies


def main():
    all_movies = []
    for lang_name, qid in LANGUAGES.items():
        print(f"Fetching {lang_name} ({qid})...", flush=True)
        items = fetch_language_movies(lang_name, qid, target=1000)
        print(f"  -> fetched {len(items)} {lang_name} movies", flush=True)
        all_movies.extend(items)
        time.sleep(1.5)

    out_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "extra_movies.json")
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(all_movies, f, ensure_ascii=False)
    print(f"Saved {len(all_movies)} total movies to {out_path}")


if __name__ == "__main__":
    main()
