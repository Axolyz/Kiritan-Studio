from analysis import STOP, N, consonant, ms, np, spans, reliable


def split(c, start, release, end):
    if release is not None and release > start + 0.012:
        return (start + release) / 2, "gap"
    if c in STOP or c in ("r", "ry") or end - start < 0.026:
        return start, "single_attack"
    return start + 0.46 * (end - start), "crossfade"


def candidates(R, F, load):
    reviews = {r["unit"]: r["use"] for r in load("listening.csv")}
    trims = {r["unit"]: float(r["end_s"]) for r in load("trims.csv")}
    rows = []
    for i, r in enumerate(R):

        def val(x):
            return float(r[x]) if r[x] else None

        def emit(
            kind,
            key,
            start,
            anchor,
            end,
            pitch,
            usable,
            style,
            reason="",
            target_c="",
            spread=None,
        ):
            assert start <= anchor <= end and start < end, (
                r["id"],
                kind,
                start,
                anchor,
                end,
            )
            unit = kind + "-" + r["id"]
            use = reviews.get(unit, "")
            flags = r["flags"].split("|")
            if pitch is None or not usable:
                reason = reason or "unmeasured"
            if use == "avoid":
                reason = "listen_reject"
            if use == "context":
                reason = "context_only"
            rows.append(
                dict(
                    unit=unit,
                    kind=kind,
                    key=key,
                    clip=r["clip"],
                    start_s=start,
                    solo_start_s=val("attack_s") if kind == "CV" else start,
                    release_s=val("release_s") if kind == "CV" else None,
                    anchor_s=anchor,
                    end_s=end,
                    midi=pitch,
                    usable_ms=usable,
                    style=style,
                    before=r["before"],
                    after=r["after"],
                    consonant=target_c,
                    spread_cent=spread if kind != "END" else val("spread_cent"),
                    color_drift=val("color_drift") if kind in ("CV", "V") else None,
                    source=r["id"],
                    exclude=reason,
                    heard=use,
                    flags="|".join(flags),
                )
            )

        c, v = r["c"], r["v"]
        a, b = val("vowel_s"), val("end_s")
        l = val("attack_s")
        style = "plain"
        if c:
            l, style = split(c, l, val("release_s"), a)
        flags = set(r["flags"].split("|"))
        reason = ""
        if "broken" in flags or "late_voicing" in flags:
            reason = "unstable_attack"
        if "possible_devoicing" in flags or "weak_voicing" in flags:
            reason = "weak"
        if c and "brief_attack" in flags:
            reason = "short_attack"
        if "geminate" in flags:
            reason = "geminate"
        # Keep ending material independently. Normal CV preview stops at last reliable core.
        end = min(b, val("effective_end_s") or b)
        # END is an alternative use of the same recording. A pitch scoop in a
        # voiced vowel can be kept when the resampler will impose the score F0.
        if "ending" in flags and val("stable_end_s") is not None:
            end = min(end, val("stable_end_s"))
        if val("stretch_end_s") and val("stretch_end_s") > end:
            reason = "disjoint_core"
        if not c and r["before"] in N and "gap_before" not in flags:
            style = "linked"
        kind = "CV" if c else "V"
        length, pitch, spread = val("stretch_ms"), val("pitch_midi"), val("spread_cent")
        if (
            kind + "-" + r["id"] in trims
            and length
            and val("stretch_start_s") + 0.030 <= trims[kind + "-" + r["id"]] < end
        ):
            cut = trims[kind + "-" + r["id"]]
            assert a < cut < end
            end = cut
            length = ms(min(end, val("stretch_end_s")) - val("stretch_start_s"))
            assert length >= 30
            y = F[r["clip"]][
                round(val("stable_start_s") * 100) : round(
                    min(end, val("stable_end_s")) * 100
                )
            ]
            p10, pitch, p90 = np.percentile(
                69 + 12 * np.log2(y[reliable(y), 0] / 440), [10, 50, 90]
            )
            spread = float((p90 - p10) * 100)
        emit(kind, r["cv"], l, a, end, pitch, length, style, reason, c, spread)
        if val("tail_start_s") is not None and val("tail_start_s") < b:
            t = val("tail_start_s")
            emit(
                "END",
                v + " -",
                max(a, t - 0.10),
                t,
                b,
                val("pitch_midi"),
                ms(b - t),
                "natural",
                "brief_end" if b - t < 0.02 else "",
            )
        if not consonant(r["after"]):
            continue
        following = R[i + 1]
        assert following["clip"] == r["clip"] and following["c"] == r["after"]
        assert abs(float(following["attack_s"]) - b) < 1e-6
        end, style = split(
            r["after"], b, val("next_release_s"), float(following["vowel_s"])
        )
        y = F[r["clip"]][round(a * 100) : round(b * 100)]
        runs = spans(reliable(y))
        pitch = usable = None
        reason = ""
        start = max(a, b - 0.105)
        if len(runs):
            x, z = runs[-1]
            if z - x >= 3:
                idx = round(a * 100)
                start = max(a + min(0.038, (b - a) * 0.42), (idx + x) / 100, b - 0.130)
                # Do not measure pitch in the part trimmed off the VC.
                x = max(x, round(start * 100) - idx)
                if z - x < 3:
                    reason = "short_join"
                seg = y[max(x, z - 6) : z, 0]
                pitch = (
                    float(np.median(69 + 12 * np.log2(seg / 440)))
                    if z - x >= 3
                    else None
                )
                usable = ms(max(0, min(b, (idx + z) / 100) - start))
                if b - (idx + z) / 100 > 0.035 or usable < 35:
                    reason = "weak_join"
        if r["after"] in {"k", "p", "t", "ts", "ch", "ky", "py"} and style != "gap":
            reason = "unresolved_gap"
        emit(
            "VC",
            v + " " + r["after"],
            start,
            b,
            end,
            pitch,
            usable,
            style,
            reason,
            r["after"],
        )
    assert set(reviews) <= {r["unit"] for r in rows}
    assert set(trims) <= {r["unit"] for r in rows}

    return rows
