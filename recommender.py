"""Content-based movie recommendation engine built from movierecommended.ipynb."""

import ast
import json
import os
import pandas as pd
from nltk.stem.porter import PorterStemmer
from sklearn.feature_extraction.text import CountVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from indian_movies import MULTILINGUAL_MOVIES

LANGUAGE_NAMES = {
    "en": "English",
    "hi": "Hindi",
    "kn": "Kannada",
    "ml": "Malayalam",
    "ta": "Tamil",
    "te": "Telugu",
    "fr": "French",
    "es": "Spanish",
    "ja": "Japanese",
    "ko": "Korean",
    "zh": "Chinese",
    "de": "German",
    "it": "Italian",
}


def _parse_names(raw, limit=None):
    """Extract 'name' fields from a TMDB JSON-string list."""
    names = []
    for item in ast.literal_eval(raw):
        names.append(item["name"])
        if limit is not None and len(names) >= limit:
            break
    return names


def _fetch_director(raw):
    """Extract the director's name from the TMDB crew JSON-string."""
    for item in ast.literal_eval(raw):
        if item.get("job") == "Director":
            return [item["name"]]
    return []


def _collapse_spaces(items):
    """Remove spaces inside multi-word tags so names stay single tokens."""
    return [item.replace(" ", "") for item in items]


class MovieRecommender:
    """Loads TMDB + multilingual movies and computes cosine similarity."""

    def __init__(self, base_dir=None):
        if base_dir is None:
            here = os.path.dirname(os.path.abspath(__file__))
            parent = os.path.dirname(here)
            base_dir = here if os.path.exists(os.path.join(here, "tmdb_5000_movies.csv")) else parent

        credits = pd.read_csv(os.path.join(base_dir, "tmdb_5000_credits.csv"))
        movies = pd.read_csv(os.path.join(base_dir, "tmdb_5000_movies.csv"))
        movies = movies.merge(credits, on="title")

        movies = movies[
            [
                "movie_id",
                "title",
                "original_language",
                "release_date",
                "overview",
                "genres",
                "keywords",
                "cast",
                "crew",
            ]
        ].dropna(subset=["overview", "genres", "keywords", "cast", "crew"]).copy()

        movies["language"] = movies["original_language"].map(
            lambda code: LANGUAGE_NAMES.get(code, str(code).upper())
        )
        movies["genres_list"] = movies["genres"].apply(_parse_names)
        movies["keywords_list"] = movies["keywords"].apply(_parse_names)
        movies["cast_list"] = movies["cast"].apply(lambda raw: _parse_names(raw, limit=3))
        movies["crew_list"] = movies["crew"].apply(_fetch_director)
        movies["overview_text"] = movies["overview"].astype(str)
        movies["year"] = movies["release_date"].fillna("").astype(str).str[:4]

        tmdb_df = movies[
            [
                "movie_id",
                "title",
                "language",
                "year",
                "overview_text",
                "genres_list",
                "keywords_list",
                "cast_list",
                "crew_list",
            ]
        ].copy()

        existing_titles = set(tmdb_df["title"].str.lower())
        extra_sources = list(MULTILINGUAL_MOVIES)
        extra_json_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "extra_movies.json")
        if os.path.exists(extra_json_path):
            with open(extra_json_path, encoding="utf-8") as f:
                extra_sources.extend(json.load(f))

        extra_rows = []
        for item in extra_sources:
            title_key = item["title"].lower()
            if title_key in existing_titles:
                continue
            existing_titles.add(title_key)
            extra_rows.append(
                {
                    "movie_id": item["movie_id"],
                    "title": item["title"],
                    "language": item["language"],
                    "year": str(item.get("release_date", ""))[:4],
                    "overview_text": item["overview"],
                    "genres_list": item["genres"],
                    "keywords_list": item["keywords"],
                    "cast_list": item["cast"][:3],
                    "crew_list": item["crew"][:1],
                }
            )

        if extra_rows:
            extra_df = pd.DataFrame(extra_rows)
            self.df = pd.concat([tmdb_df, extra_df], ignore_index=True)
        else:
            self.df = tmdb_df.reset_index(drop=True)

        stemmer = PorterStemmer()

        def build_tags(row):
            tokens = (
                row["overview_text"].split()
                + _collapse_spaces(row["genres_list"])
                + _collapse_spaces(row["cast_list"])
                + _collapse_spaces(row["crew_list"])
                + _collapse_spaces(row["keywords_list"])
            )
            return " ".join(stemmer.stem(token.lower()) for token in tokens)

        self.df["tags"] = self.df.apply(build_tags, axis=1)

        self.cv = CountVectorizer(max_features=5000, stop_words="english")
        self.vectors = self.cv.fit_transform(self.df["tags"])

        # Fast case-insensitive lookup
        self._title_to_idx = {}
        for idx, title in enumerate(self.df["title"]):
            key = title.lower()
            if key not in self._title_to_idx:
                self._title_to_idx[key] = idx

    def _serialize_movie(self, idx, score=None):
        row = self.df.iloc[idx]
        data = {
            "movie_id": str(row["movie_id"]),
            "title": row["title"],
            "language": row["language"],
            "year": row["year"] or "",
            "genres": row["genres_list"][:3],
            "cast": row["cast_list"][:3],
            "director": row["crew_list"][0] if row["crew_list"] else "",
            "overview": row["overview_text"],
        }
        if score is not None:
            data["match_percent"] = max(1, min(99, round(float(score) * 100)))
        return data

    def search_movies(self, query="", language="All", limit=15):
        """Return matching movie titles for search autocomplete."""
        df = self.df
        if language and language != "All":
            df = df[df["language"].str.lower() == language.lower()]

        if query:
            q = query.strip().lower()
            starts = df[df["title"].str.lower().str.startswith(q)]
            contains = df[
                df["title"].str.lower().str.contains(q, regex=False)
                & ~df["title"].str.lower().str.startswith(q)
            ]
            matches = pd.concat([starts, contains]).head(limit)
        else:
            matches = df.head(limit)

        return [
            {
                "title": row["title"],
                "language": row["language"],
                "year": row["year"] or "",
            }
            for _, row in matches.iterrows()
        ]

    def recommend(self, title, language="All", top_n=8):
        """Recommend top_n similar movies across all languages (or a selected language)."""
        idx = self._title_to_idx.get(title.strip().lower())
        if idx is None:
            # Partial fallback if exact title not matched
            matches = self.df[self.df["title"].str.lower().str.contains(title.strip().lower(), regex=False)]
            if matches.empty:
                return None, []
            idx = int(matches.index[0])

        distances = cosine_similarity(self.vectors[idx], self.vectors).ravel()
        ranked = sorted(enumerate(distances), key=lambda x: x[1], reverse=True)

        recommendations = []
        lang_filter = language.lower() if language and language != "All" else None

        for candidate_idx, score in ranked:
            if candidate_idx == idx:
                continue
            if lang_filter and self.df.iloc[candidate_idx]["language"].lower() != lang_filter:
                continue
            recommendations.append(self._serialize_movie(candidate_idx, score=score))
            if len(recommendations) >= top_n:
                break

        return self._serialize_movie(idx), recommendations

    def get_featured(self):
        """Return curated sample titles from each supported language."""
        picks = [
            "Kantara",
            "K.G.F: Chapter 1",
            "3 Idiots",
            "Drishyam (Malayalam)",
            "Vikram",
            "RRR",
            "Batman Begins",
            "Inception",
        ]
        featured = []
        for title in picks:
            idx = self._title_to_idx.get(title.lower())
            if idx is not None:
                featured.append(
                    {
                        "title": self.df.iloc[idx]["title"],
                        "language": self.df.iloc[idx]["language"],
                    }
                )
        return featured
