"""Build browser-sized analytics from the full Spotify chart dataset.

The source files use tab separators despite their .csv suffix.  All chart rows
are streamed; raw daily records are never copied to the frontend bundle.
"""
from __future__ import annotations

import ast
import csv
import json
import math
import statistics
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
OUT = ROOT / "public" / "data"
REPORTS = ROOT / "reports"

REGIONS = {
    "us":"North America","ca":"North America","mx":"North America",
    "ar":"Latin America","bo":"Latin America","br":"Latin America","cl":"Latin America","co":"Latin America","cr":"Latin America","do":"Latin America","ec":"Latin America","gt":"Latin America","hn":"Latin America","ni":"Latin America","pa":"Latin America","pe":"Latin America","py":"Latin America","sv":"Latin America","uy":"Latin America",
    "at":"Europe","be":"Europe","bg":"Europe","ch":"Europe","cy":"Europe","cz":"Europe","de":"Europe","dk":"Europe","ee":"Europe","es":"Europe","fi":"Europe","fr":"Europe","gb":"Europe","gr":"Europe","hu":"Europe","ie":"Europe","is":"Europe","it":"Europe","lt":"Europe","lu":"Europe","lv":"Europe","nl":"Europe","no":"Europe","pl":"Europe","pt":"Europe","ro":"Europe","ru":"Europe","se":"Europe","sk":"Europe","tr":"Europe","ua":"Europe",
    "hk":"East Asia","jp":"East Asia","kr":"East Asia","tw":"East Asia",
    "id":"Southeast Asia","my":"Southeast Asia","ph":"Southeast Asia","sg":"Southeast Asia","th":"Southeast Asia","vn":"Southeast Asia",
    "au":"Oceania","nz":"Oceania",
    "ae":"Middle East & Africa","eg":"Middle East & Africa","il":"Middle East & Africa","ma":"Middle East & Africa","sa":"Middle East & Africa","za":"Middle East & Africa","in":"South Asia",
    "global":"Global",
}
DIFFUSION_REGION_ORDER = ("North America", "Latin America", "Europe", "East Asia", "Southeast Asia", "Oceania", "Middle East & Africa", "South Asia")
DIFFUSION_REGIONS = set(DIFFUSION_REGION_ORDER)
DIFFUSION_COVERAGE_START = date(2021, 9, 1).toordinal()
DIFFUSION_COVERAGE_END = date(2022, 2, 28).toordinal()

GENRES = ["流行", "嘻哈/说唱", "电子", "摇滚", "R&B/灵魂", "拉丁", "乡村/民谣", "其他"]


def genre_group(genres: list[str]) -> str:
    text = " ".join(genres).lower()
    rules = [
        ("嘻哈/说唱", ("hip hop", "rap", "trap", "drill")),
        ("电子", ("edm", "electro", "house", "techno", "dance", "trance")),
        ("摇滚", ("rock", "metal", "punk", "grunge")),
        ("R&B/灵魂", ("r&b", "soul", "funk", "motown")),
        ("拉丁", ("latin", "reggaeton", "salsa", "bachata", "sertanejo")),
        ("乡村/民谣", ("country", "folk", "americana", "bluegrass")),
        ("流行", ("pop", "k-pop", "j-pop", "indie pop")),
    ]
    for label, keys in rules:
        if any(key in text for key in keys):
            return label
    return "其他"


def parse_list(value: str) -> list[str]:
    try:
        result = ast.literal_eval(value)
        return result if isinstance(result, list) else []
    except (ValueError, SyntaxError):
        return []


def load_features() -> tuple[dict[str, dict], dict[str, str]]:
    artist_genre: dict[str, str] = {}
    for path in (DATA / "artists").glob("*/*-artists-all_time.csv"):
        with path.open("r", encoding="utf-8", newline="") as handle:
            for row in csv.DictReader(handle, delimiter="\t"):
                artist_genre.setdefault(row["artist_id"], genre_group(parse_list(row.get("genres", ""))))

    features: dict[str, dict] = {}
    song_names: dict[str, str] = {}
    audio_keys = ("danceability", "energy", "valence", "speechiness", "acousticness", "tempo")
    paths = [DATA / "songs" / "spotify_hit_songs_dataset_complete.csv"]
    paths.extend((DATA / "songs" / "regional").glob("*/*.csv"))
    for path in paths:
        with path.open("r", encoding="utf-8", newline="") as handle:
            for row in csv.DictReader(handle, delimiter="\t"):
                track = row.get("song_id")
                if not track or track in features:
                    continue
                artists = parse_list(row.get("artist_id", ""))
                item = {"genre": artist_genre.get(artists[0], "其他") if artists else "其他"}
                complete = True
                for key in audio_keys:
                    try:
                        item[key] = float(row[key])
                    except (KeyError, TypeError, ValueError):
                        complete = False
                        break
                # Genre coverage must not depend on all six audio fields being
                # present.  Downstream code checks audio completeness separately.
                if not complete:
                    for key in audio_keys:
                        item.pop(key, None)
                features[track] = item
                song_names[track] = row.get("song_name", "")
    return features, song_names


def weight(rank: int) -> float:
    return 1 / math.log2(rank + 1)


def entropy(counter: Counter) -> float | None:
    total = sum(counter.values())
    active = sum(1 for value in counter.values() if value > 0)
    if not total or active < 2:
        return None
    return -sum((v / total) * math.log(v / total) for v in counter.values() if v) / math.log(len(GENRES))


def median(values: list[float]) -> float | None:
    return round(statistics.median(values), 3) if values else None


def quantile(values: list[int], q: float) -> int:
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, round((len(ordered) - 1) * q))] if ordered else 0


def percentile(values: list[float], q: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    return round(ordered[min(len(ordered) - 1, round((len(ordered) - 1) * q))], 3)


def weighted_jaccard(a: dict[str, float], b: dict[str, float]) -> float:
    total_a, total_b = sum(a.values()), sum(b.values())
    if not total_a or not total_b:
        return 0
    # Compare composition rather than observation volume.  Without this
    # normalization, otherwise identical markets observed for 20 and 31 days
    # receive an artificial similarity penalty.
    a = {key: value / total_a for key, value in a.items()}
    b = {key: value / total_b for key, value in b.items()}
    keys = a.keys() | b.keys()
    den = sum(max(a.get(k, 0), b.get(k, 0)) for k in keys)
    return sum(min(a.get(k, 0), b.get(k, 0)) for k in keys) / den if den else 0


def clipped(scores: dict[str, float], top_n: int) -> dict[str, float]:
    # ``top`` and ``equal_top`` preserve Counter.most_common ordering.
    return dict(list(scores.items())[:top_n])


def spearman(a: dict[str, float], b: dict[str, float]) -> float | None:
    common = set(a) & set(b)
    if len(common) < 10:
        return None
    def average_ranks(scores: dict[str, float]) -> dict[str, float]:
        ordered = sorted(scores.items(), key=lambda item: (-item[1], item[0]))
        ranks: dict[str, float] = {}
        index = 0
        while index < len(ordered):
            end = index + 1
            while end < len(ordered) and math.isclose(ordered[end][1], ordered[index][1], rel_tol=0, abs_tol=1e-12):
                end += 1
            average = ((index + 1) + end) / 2
            for track, _ in ordered[index:end]:
                ranks[track] = average
            index = end
        return ranks
    ar, br = average_ranks(a), average_ranks(b)
    xs, ys = [ar[k] for k in common], [br[k] for k in common]
    mx, my = statistics.mean(xs), statistics.mean(ys)
    num = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
    den = math.sqrt(sum((x - mx) ** 2 for x in xs) * sum((y - my) ** 2 for y in ys))
    return num / den if den else None


def js_similarity(a: Counter, b: Counter) -> float:
    total_a, total_b = sum(a.values()), sum(b.values())
    if not total_a or not total_b:
        return 0
    pa = [a[g] / total_a for g in GENRES]
    pb = [b[g] / total_b for g in GENRES]
    mid = [(x + y) / 2 for x, y in zip(pa, pb)]
    def kl(p, m):
        return sum(x * math.log(x / y) for x, y in zip(p, m) if x and y)
    return max(0, 1 - (kl(pa, mid) + kl(pb, mid)) / (2 * math.log(2)))


def audio_similarity(a: list[float], b: list[float]) -> float:
    if not a or not b:
        return 0
    # tempo is normalized to the typical 0..220 BPM range.
    av = a[:5] + [a[5] / 220]
    bv = b[:5] + [b[5] / 220]
    return max(0, 1 - math.sqrt(sum((x-y)**2 for x, y in zip(av, bv))) / math.sqrt(6))


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    REPORTS.mkdir(parents=True, exist_ok=True)
    features, song_names = load_features()

    monthly: dict[tuple[str, str], dict] = {}
    appearances: dict[str, dict[str, list[int]]] = defaultdict(dict)
    quality = {"rows": 0, "valid": 0, "invalid_rank": 0, "duplicates": 0, "invalid_date": 0, "missing_streams": 0}
    market_ranges: dict[str, list[int]] = {}

    def fresh_month():
        return {"records": 0, "streams": 0, "days": set(), "tracks": Counter(), "equal": Counter(),
                "genres": Counter(), "audio": [0.0]*6, "audio_n": 0,
                "turnover": [], "day_gaps": 0}

    for path in sorted((DATA / "charts" / "regional").glob("*.csv")):
        market = path.stem.rsplit("_", 1)[-1].lower()
        current_day = None
        current_ordinal = None
        previous_ordinal = None
        previous_tracks: set[str] | None = None
        day_tracks: set[str] = set()
        seen_ranks: set[int] = set()
        bucket = None

        def finish_day() -> None:
            nonlocal previous_tracks, previous_ordinal
            if current_day is None or current_ordinal is None:
                return
            day_bucket = monthly[(market, current_day[:7])]
            if previous_tracks is not None and previous_ordinal is not None:
                gap = current_ordinal - previous_ordinal
                if gap == 1:
                    union = day_tracks | previous_tracks
                    day_bucket["turnover"].append(1 - len(day_tracks & previous_tracks) / len(union) if union else 0)
                elif gap > 1:
                    day_bucket["day_gaps"] += gap - 1
            previous_tracks = set(day_tracks)
            previous_ordinal = current_ordinal

        with path.open("r", encoding="utf-8", newline="") as handle:
            for row in csv.DictReader(handle, delimiter="\t"):
                quality["rows"] += 1
                try:
                    ordinal = date.fromisoformat(row["Date"]).toordinal()
                    rank = int(row["Position"])
                    if rank < 1 or rank > 200:
                        quality["invalid_rank"] += 1
                        continue
                except (ValueError, KeyError):
                    quality["invalid_date"] += 1
                    continue
                track = row.get("ID", "")
                if not track:
                    continue
                day = row["Date"]
                month = day[:7]
                if day != current_day:
                    finish_day()
                    day_tracks, seen_ranks = set(), set()
                    current_day, current_ordinal = day, ordinal
                    bucket = monthly.setdefault((market, month), fresh_month())
                if rank in seen_ranks:
                    quality["duplicates"] += 1
                    continue
                seen_ranks.add(rank)
                assert bucket is not None
                try:
                    streams = int(row.get("Streams", "0").replace(",", ""))
                except ValueError:
                    streams = 0
                    quality["missing_streams"] += 1
                w = weight(rank)
                bucket["records"] += 1
                bucket["streams"] += streams
                bucket["days"].add(day)
                bucket["tracks"][track] += w
                bucket["equal"][track] += 1
                day_tracks.add(track)
                feat = features.get(track)
                if feat:
                    bucket["genres"][feat["genre"]] += w
                    audio_keys = ("danceability","energy","valence","speechiness","acousticness","tempo")
                    if all(key in feat for key in audio_keys):
                        for idx, key in enumerate(audio_keys):
                            bucket["audio"][idx] += feat[key]
                        bucket["audio_n"] += 1
                state = appearances[track].get(market)
                if state is None:
                    appearances[track][market] = [ordinal, ordinal, 1]
                else:
                    state[1] = ordinal
                    state[2] += 1
                quality["valid"] += 1
                rng = market_ranges.setdefault(market, [ordinal, ordinal])
                rng[0], rng[1] = min(rng[0], ordinal), max(rng[1], ordinal)
        finish_day()

    top: dict[tuple[str, str], dict[str, float]] = {}
    equal_top: dict[tuple[str, str], dict[str, float]] = {}
    for key, bucket in monthly.items():
        top[key] = dict(bucket["tracks"].most_common(200))
        equal_top[key] = dict(bucket["equal"].most_common(200))
    variants = {
        key: [clipped(top[key], n) for n in (20, 50, 200)]
        + [{track: 1.0 for track in list(equal_top[key])[:n]} for n in (20, 50, 200)]
        for key in top
    }

    metrics = []
    complete_market_counts = Counter()
    for (market, month), bucket in sorted(monthly.items()):
        global_set = top.get(("global", month), {})
        global_equal = equal_top.get(("global", month), {})
        global_similarities = {}
        for idx, key_name in enumerate(("rank20", "rank50", "rank200", "equal20", "equal50", "equal200")):
            global_similarities[key_name] = round(weighted_jaccard(variants[(market, month)][idx], variants[("global", month)][idx]), 4) if global_set else None
        audio = [round(v / bucket["audio_n"], 4) for v in bucket["audio"]] if bucket["audio_n"] else []
        metrics.append({
            "market": market, "month": month, "records": bucket["records"], "tracks": len(bucket["tracks"]),
            "days": len(bucket["days"]), "streams": bucket["streams"], "turnover": round(statistics.mean(bucket["turnover"]), 4) if bucket["turnover"] else None,
            "diversity": round(entropy(bucket["genres"]), 4) if entropy(bucket["genres"]) is not None else None,
            "globalSimilarity": global_similarities["rank50"] if market != "global" else 1, "globalSimilarities": global_similarities,
            "genres": [round(bucket["genres"][g], 3) for g in GENRES], "audio": audio,
            "gaps": bucket["day_gaps"],
        })
        if market != "global" and len(bucket["days"]) >= 20:
            complete_market_counts[month] += 1

    months = sorted({month for _, month in monthly})
    markets = sorted(m for m in market_ranges if m != "global")
    similarities = []
    region_month: dict[tuple[str, str], dict] = {}
    homogenization = []
    for month in months:
        active = [m for m in markets if (m, month) in top and len(monthly[(m, month)]["days"]) >= 20]
        pair_values = []
        pair_variant_values = [[] for _ in range(6)]
        pair_details = []
        region_profiles = defaultdict(lambda: {"tracks": Counter(), "genres": Counter(), "audio": [0.0]*6, "n": 0, "markets": 0})
        region_variant_profiles = defaultdict(lambda: [Counter() for _ in range(6)])
        for i, a in enumerate(active):
            for b in active[i+1:]:
                aa, bb = top[(a, month)], top[(b, month)]
                j = weighted_jaccard(variants[(a, month)][1], variants[(b, month)][1])
                s = spearman(variants[(a, month)][1], variants[(b, month)][1])
                common = len(set(variants[(a, month)][1]) & set(variants[(b, month)][1]))
                j_values, s_values, common_values = [], [], []
                for la, rb in zip(variants[(a, month)], variants[(b, month)]):
                    value = spearman(la, rb)
                    j_values.append(round(weighted_jaccard(la, rb), 4))
                    s_values.append(round(value, 4) if value is not None else None)
                    common_values.append(len(set(la) & set(rb)))
                similarities.append([month, a, b, round(j, 4), round(s, 4) if s is not None else None, common, j_values, s_values, common_values])
                pair_values.append(j)
                for idx, value in enumerate(j_values): pair_variant_values[idx].append(value)
                bucket_a, bucket_b = monthly[(a, month)], monthly[(b, month)]
                genre_value = js_similarity(bucket_a["genres"], bucket_b["genres"])
                audio_a = [value / bucket_a["audio_n"] for value in bucket_a["audio"]] if bucket_a["audio_n"] else []
                audio_b = [value / bucket_b["audio_n"] for value in bucket_b["audio"]] if bucket_b["audio_n"] else []
                pair_details.append({"a": a, "b": b, "songVariants": j_values,
                    "genre": round(genre_value, 4), "audio": round(audio_similarity(audio_a, audio_b), 4)})
            bucket = monthly[(a, month)]
            profile = region_profiles[REGIONS.get(a, "Other")]
            profile["tracks"].update(top[(a, month)])
            for idx, scores in enumerate(variants[(a, month)]): region_variant_profiles[REGIONS.get(a, "Other")][idx].update(scores)
            profile["genres"].update(bucket["genres"])
            if bucket["audio_n"]:
                values = [v / bucket["audio_n"] for v in bucket["audio"]]
                for idx, value in enumerate(values): profile["audio"][idx] += value
                profile["n"] += 1
            profile["markets"] += 1
        region_pairs = []
        region_names = sorted(region_profiles)
        for region, profile in region_profiles.items():
            if profile["n"]: profile["audio"] = [v/profile["n"] for v in profile["audio"]]
            region_month[(region, month)] = profile
        for i, a in enumerate(region_names):
            for b in region_names[i+1:]:
                pa, pb = region_profiles[a], region_profiles[b]
                song_variants = [round(weighted_jaccard(region_variant_profiles[a][idx], region_variant_profiles[b][idx]), 4) for idx in range(6)]
                region_pairs.append({"a":a,"b":b,"song":song_variants[1],"songVariants":song_variants,
                    "genre":round(js_similarity(pa["genres"],pb["genres"]),4),"audio":round(audio_similarity(pa["audio"],pb["audio"]),4),
                    "pairs":pa["markets"]*pb["markets"]})
        homogenization.append({"month":month,"song":round(statistics.mean(pair_values),4) if pair_values else None,
            "songVariants":[round(statistics.mean(values),4) if values else None for values in pair_variant_values],
            "genre":round(statistics.mean(p["genre"] for p in region_pairs),4) if region_pairs else None,
            "audio":round(statistics.mean(p["audio"] for p in region_pairs),4) if region_pairs else None,
            "markets":len(active),"completeMarkets":complete_market_counts[month],"regions":region_pairs,"pairs":pair_details})

    coverages = [sum(1 for market in states if market != "global") for states in appearances.values()]
    raw_thresholds = [quantile(coverages, q) for q in (.25, .5, .75)]
    # Discrete market counts can make adjacent quantiles equal.  Keep the
    # data-derived cut points but enforce non-empty, strictly increasing bands.
    thresholds = [max(1, raw_thresholds[0])]
    thresholds.append(max(thresholds[0] + 1, raw_thresholds[1]))
    thresholds.append(max(thresholds[1] + 1, raw_thresholds[2]))

    # Cultural leadership is deliberately an observation-based measure rather
    # than an artist-nationality claim.  A song contributes exactly one point
    # on its first observed chart date.  When it debuts in n markets on that
    # date, each market receives 1 / n so simultaneous launches are not counted
    # n times.
    leadership_daily: dict[tuple[str, str], dict[str, float | int]] = defaultdict(
        lambda: {"score": 0.0, "tracks": 0, "localScore": 0.0, "localTracks": 0}
    )
    for states in appearances.values():
        market_states = [(market, state) for market, state in states.items() if market != "global"]
        if not market_states:
            continue
        first = min(state[0] for _, state in market_states)
        earliest = [market for market, state in market_states if state[0] == first]
        share = 1 / len(earliest)
        local_only = len(market_states) == 1
        first_day = date.fromordinal(first).isoformat()
        for market in earliest:
            bucket = leadership_daily[(first_day, market)]
            bucket["score"] = float(bucket["score"]) + share
            bucket["tracks"] = int(bucket["tracks"]) + 1
            if local_only:
                bucket["localScore"] = float(bucket["localScore"]) + share
                bucket["localTracks"] = int(bucket["localTracks"]) + 1
    leadership = {
        "method": "fractional-first-appearance",
        "events": [
            [day, market, round(float(values["score"]), 6), int(values["tracks"]),
             round(float(values["localScore"]), 6), int(values["localTracks"])]
            for (day, market), values in sorted(leadership_daily.items())
        ],
    }

    diffusion = []
    cohort_by_early: dict[str, list[str]] = defaultdict(list)
    candidate_by_early: Counter = Counter()
    for track, states in appearances.items():
        market_states = [(market, state) for market, state in states.items() if market != "global"]
        if len(market_states) < 2:
            continue
        first = min(state[0] for _, state in market_states)
        if first < DIFFUSION_COVERAGE_START or first > DIFFUSION_COVERAGE_END:
            continue
        for market, state in market_states:
            if state[0] <= first + 2:
                candidate_by_early[market] += 1
        earliest_markets = [market for market, state in market_states if state[0] == first]
        # A directional diffusion cohort needs an observable lead. Songs with
        # multiple same-day earliest markets are co-launches, not evidence that
        # one market transmitted the song to another.
        if len(earliest_markets) == 1:
            cohort_by_early[earliest_markets[0]].append(track)
    def coverage_type(count: int) -> str:
        if count <= thresholds[0]: return "local"
        if count <= thresholds[1]: return "regional"
        if count <= thresholds[2]: return "crossRegion"
        return "global"

    def fresh_group():
        return {
            "destinations": defaultdict(lambda: {"delays": [], "retention": [], "tracks": 0}),
            "chains": Counter(),
            "paths": Counter(),
            "pathDelays": {},
            "waves": Counter(),
            "coverage": [],
            "cohort": 0,
        }

    def export_group(group: dict) -> dict:
        total = group["cohort"]
        path_rows = []
        for path, count in group["paths"].most_common(8):
            delay_columns = group["pathDelays"].get(path, [])
            path_rows.append({
                "stages": [list(stage) for stage in path],
                "regions": list(dict.fromkeys(region for stage in path for region in stage)),
                "days": [median(values) for values in delay_columns],
                "daysP75": [percentile(values, .75) for values in delay_columns],
                "tracks": count,
                "ratio": round(count / total, 4) if total else 0,
            })
        wave_days = sorted({day for day, _ in group["waves"]})
        return {"cohort": total, "medianCoverage": median(group["coverage"]),
            "destinations":[{"market":m,"delay":median(v["delays"]),"delayP75":percentile(v["delays"], .75),"delayP90":percentile(v["delays"], .90),
                "retention":median(v["retention"]),"retentionQ1":percentile(v["retention"], .25),"retentionQ3":percentile(v["retention"], .75),
                "tracks":v["tracks"],"ratio":round(v["tracks"]/total,4) if total else 0,
                "arrivals":[[day,count] for day,count in sorted(Counter(min(180, delay) for delay in v["delays"]).items())]}
                for m,v in group["destinations"].items()],
            "chains":[{"source":a,"target":b,"tracks":count,"ratio":round(count/total,4) if total else 0} for (a,b),count in group["chains"].most_common(20)],
            "paths": path_rows,
            "waves":[[day, *[group["waves"].get((day, region), 0) for region in DIFFUSION_REGION_ORDER]] for day in wave_days]}

    for early, cohort in cohort_by_early.items():
        groups = defaultdict(fresh_group)
        for track in cohort:
            states = appearances[track]
            first = min(v[0] for m, v in states.items() if m != "global")
            coverage_count = sum(1 for m in states if m != "global")
            cover = coverage_type(coverage_count)
            genre = features.get(track, {}).get("genre", "其他")
            keys = ("all|all", f"{cover}|all", f"all|{genre}", f"{cover}|{genre}")
            market_arrivals = []
            for market, state in states.items():
                if market != "global" and state[0] <= DIFFUSION_COVERAGE_END:
                    # Retention is the number of observed chart days, not the
                    # first-to-last calendar span (which would include gaps).
                    market_arrivals.append((market, state[0] - first, state[2]))
            region_delays = {}
            for market, delay, _ in market_arrivals:
                region = REGIONS.get(market, "Other")
                if region in DIFFUSION_REGIONS:
                    region_delays[region] = min(delay, region_delays.get(region, delay))
            stage_regions = defaultdict(list)
            for region, delay in region_delays.items():
                stage_regions[delay].append(region)
            ordered_stages = [
                tuple(sorted(stage_regions[delay], key=DIFFUSION_REGION_ORDER.index))
                for delay in sorted(stage_regions)
            ]
            ordered_stage_days = sorted(stage_regions)
            for key in keys:
                group = groups[key]
                group["cohort"] += 1
                group["coverage"].append(coverage_count)
                for market, delay, retention in market_arrivals:
                    dest = group["destinations"][market]
                    dest["delays"].append(delay); dest["retention"].append(retention); dest["tracks"] += 1
                    region = REGIONS.get(market, "Other")
                    if region in DIFFUSION_REGIONS:
                        group["waves"][(min(180, delay), region)] += 1
                for sources, targets in zip(ordered_stages, ordered_stages[1:]):
                    for a in sources:
                        for b in targets:
                            group["chains"][(a,b)] += 1
                if sum(len(stage) for stage in ordered_stages) >= 2:
                    path = tuple(ordered_stages[:5])
                    group["paths"][path] += 1
                    delay_columns = group["pathDelays"].setdefault(path, [[] for _ in path])
                    for index, delay in enumerate(ordered_stage_days[:5]):
                        delay_columns[index].append(delay)
        exported = {key: export_group(value) for key, value in groups.items()}
        default = exported["all|all"]
        diffusion.append({
            "early": early,
            "candidate": candidate_by_early[early],
            "excludedNonLeading": max(0, candidate_by_early[early] - len(cohort)),
            **default,
            "groups": exported,
        })

    metadata = {
        "dataset":"Spotify Regional Charts (Top 200)", "generatedAt":date.today().isoformat(),
        "months":months, "genres":GENRES, "regions":REGIONS, "markets":markets,
        "coverageThresholds":{"local":thresholds[0],"regional":thresholds[1],"crossRegion":thresholds[2]},
        "quality":quality, "featureTracks":len(features), "sourceFiles":len(list((DATA/"charts"/"regional").glob("*.csv"))),
        "marketRanges":{m:[date.fromordinal(v[0]).isoformat(),date.fromordinal(v[1]).isoformat()] for m,v in market_ranges.items()},
        "monthCoverage":{month:complete_market_counts[month] for month in months},
    }
    (OUT / "metadata.json").write_text(json.dumps(metadata, ensure_ascii=False, separators=(",",":")), encoding="utf-8")
    (OUT / "market_month_metrics.json").write_text(json.dumps(metrics, ensure_ascii=False, separators=(",",":")), encoding="utf-8")
    (OUT / "market_similarity_month.json").write_text(json.dumps(similarities, ensure_ascii=False, separators=(",",":")), encoding="utf-8")
    (OUT / "cultural_leadership.json").write_text(json.dumps(leadership, ensure_ascii=False, separators=(",",":")), encoding="utf-8")
    (OUT / "diffusion.json").write_text(json.dumps(diffusion, ensure_ascii=False, separators=(",",":")), encoding="utf-8")
    (OUT / "homogenization_month.json").write_text(json.dumps(homogenization, ensure_ascii=False, separators=(",",":")), encoding="utf-8")

    audio_feature_tracks = sum(1 for item in features.values() if all(key in item for key in ("danceability", "energy", "valence", "speechiness", "acousticness", "tempo")))
    report = f"""# 数据质量报告\n\n生成日期：{metadata['generatedAt']}\n\n## 字段映射\n\n| 标准字段 | 原始字段 | 处理 |\n|---|---|---|\n| `track_id` | `ID` | 字符串主键 |\n| `rank` | `Position` | 1–200 整数 |\n| `streams` | `Streams` | 移除千分位后转整数 |\n| `date` | `Date` | ISO 8601 日期 |\n| `market` | `market` / 文件名后缀 | 小写 ISO 市场代码 |\n\n## 清洗结果\n\n- 原始榜单记录：{quality['rows']:,}\n- 有效记录：{quality['valid']:,}\n- 重复“市场-日期-排名”：{quality['duplicates']:,}（保留首条）\n- 无效排名：{quality['invalid_rank']:,}\n- 无效日期：{quality['invalid_date']:,}\n- 无效或缺失播放量：{quality['missing_streams']:,}\n- 有效市场：{len(markets)}\n- 榜单源文件：{metadata['sourceFiles']}\n- 可匹配流派特征的歌曲：{len(features):,}\n- 六项音频特征完整的歌曲：{audio_feature_tracks:,}\n\n## 缺失与覆盖说明\n\n缺失日期按“未观测”处理，不解释为当日榜单为空，也不跨缺口计算更新率。各市场有效日期范围已写入 `public/data/metadata.json`。流派与音频分别按自身可用性统计；榜单集合、同步度与传播使用全部有效榜单记录。\n"""
    (REPORTS / "data_quality.md").write_text(report, encoding="utf-8")
    print(json.dumps({"quality":quality,"markets":len(markets),"months":len(months),"tracks":len(appearances),"features":len(features)}, ensure_ascii=False))


if __name__ == "__main__":
    main()
