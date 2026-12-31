const searchForm = document.getElementById("search-form");
const movieInput = document.getElementById("movie-input");
const suggestionsEl = document.getElementById("suggestions");
const langFiltersEl = document.getElementById("lang-filters");
const statusMsgEl = document.getElementById("status-msg");
const selectedSection = document.getElementById("selected-section");
const resultsSection = document.getElementById("results-section");
const resultsGrid = document.getElementById("results-grid");
const resultsSubtitle = document.getElementById("results-subtitle");

let activeLanguage = "All";
let debounceTimer = null;

function posterUrl(movie) {
  const genre = (movie.genres && movie.genres[0]) || "";
  const params = new URLSearchParams({
    title: movie.title,
    year: movie.year || "",
    lang: movie.language || "Movie",
    genre,
  });
  return `/api/poster?${params.toString()}`;
}

function showError(message) {
  statusMsgEl.textContent = message;
  statusMsgEl.classList.remove("hidden");
}

function clearError() {
  statusMsgEl.classList.add("hidden");
  statusMsgEl.textContent = "";
}

function renderSelected(movie) {
  selectedSection.innerHTML = `
    <div class="selected-card">
      <img class="selected-poster" src="${posterUrl(movie)}" alt="${movie.title} poster" />
      <div class="selected-info">
        <span class="lang-badge lang-${movie.language}">${movie.language}</span>
        <h2>${movie.title} ${movie.year ? `<span class="card-year">(${movie.year})</span>` : ""}</h2>
        <div class="meta-line">
          ${movie.genres.length ? `<strong>Genres:</strong> ${movie.genres.join(", ")}` : ""}
          ${movie.director ? ` &bull; <strong>Director:</strong> ${movie.director}` : ""}
          ${movie.cast.length ? ` &bull; <strong>Cast:</strong> ${movie.cast.join(", ")}` : ""}
        </div>
        <p class="overview">${movie.overview}</p>
      </div>
    </div>
  `;
  selectedSection.classList.remove("hidden");
}

function renderRecommendations(selected, recommendations) {
  resultsGrid.innerHTML = "";
  resultsSubtitle.textContent =
    activeLanguage === "All"
      ? `Top matches across all languages for "${selected.title}"`
      : `Top ${activeLanguage} matches for "${selected.title}"`;

  recommendations.forEach((movie) => {
    const card = document.createElement("article");
    card.className = "movie-card";
    card.innerHTML = `
      <div class="poster-wrap">
        <img src="${posterUrl(movie)}" alt="${movie.title} poster" loading="lazy" />
        <span class="match-badge">${movie.match_percent}% match</span>
      </div>
      <div class="card-body">
        <div class="card-top">
          <span class="lang-badge lang-${movie.language}">${movie.language}</span>
          <span class="card-year">${movie.year || ""}</span>
        </div>
        <h3 class="card-title">${movie.title}</h3>
        <div class="card-genres">${movie.genres.join(" • ") || "Feature Film"}</div>
        <p class="card-overview">${movie.overview}</p>
      </div>
    `;
    card.addEventListener("click", () => {
      movieInput.value = movie.title;
      fetchRecommendations(movie.title);
      window.scrollTo({ top: 0, behavior: "smooth" });
    });
    resultsGrid.appendChild(card);
  });

  resultsSection.classList.remove("hidden");
}

async function fetchRecommendations(title) {
  if (!title.trim()) return;
  clearError();
  suggestionsEl.classList.add("hidden");

  try {
    const params = new URLSearchParams({
      title: title.trim(),
      lang: activeLanguage,
    });
    const res = await fetch(`/api/recommend?${params.toString()}`);
    const data = await res.json();

    if (!res.ok) {
      showError(data.error || "Could not fetch recommendations.");
      return;
    }

    renderSelected(data.selected);
    renderRecommendations(data.selected, data.recommendations);
  } catch (err) {
    showError("Network error while fetching recommendations.");
  }
}

async function fetchSuggestions(query) {
  if (!query.trim()) {
    suggestionsEl.classList.add("hidden");
    return;
  }

  try {
    const params = new URLSearchParams({ q: query.trim(), lang: "All" });
    const res = await fetch(`/api/movies?${params.toString()}`);
    const items = await res.json();

    if (!items.length) {
      suggestionsEl.classList.add("hidden");
      return;
    }

    suggestionsEl.innerHTML = "";
    items.forEach((item) => {
      const li = document.createElement("li");
      li.innerHTML = `
        <span>${item.title}</span>
        <span class="sug-meta">${item.language}${item.year ? ` • ${item.year}` : ""}</span>
      `;
      li.addEventListener("click", () => {
        movieInput.value = item.title;
        suggestionsEl.classList.add("hidden");
        fetchRecommendations(item.title);
      });
      suggestionsEl.appendChild(li);
    });
    suggestionsEl.classList.remove("hidden");
  } catch {
    suggestionsEl.classList.add("hidden");
  }
}

movieInput.addEventListener("input", () => {
  clearTimeout(debounceTimer);
  debounceTimer = setTimeout(() => fetchSuggestions(movieInput.value), 180);
});

document.addEventListener("click", (e) => {
  if (!e.target.closest(".input-wrap")) {
    suggestionsEl.classList.add("hidden");
  }
});

searchForm.addEventListener("submit", (e) => {
  e.preventDefault();
  fetchRecommendations(movieInput.value);
});

langFiltersEl.addEventListener("click", (e) => {
  const btn = e.target.closest(".pill");
  if (!btn) return;
  langFiltersEl.querySelectorAll(".pill").forEach((p) => p.classList.remove("active"));
  btn.classList.add("active");
  activeLanguage = btn.dataset.lang;
  if (movieInput.value.trim()) {
    fetchRecommendations(movieInput.value);
  }
});

document.querySelectorAll(".pick-chip").forEach((chip) => {
  chip.addEventListener("click", () => {
    movieInput.value = chip.dataset.title;
    fetchRecommendations(chip.dataset.title);
  });
});

// Load an initial recommendation on startup so the page looks great immediately
movieInput.value = "Kantara";
fetchRecommendations("Kantara");
