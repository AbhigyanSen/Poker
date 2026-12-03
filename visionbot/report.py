"""Short, readable summary of one TableRead."""


def summary(r) -> str:
    v = r.variant or "?"
    if r.variant_header and r.variant_cards and r.variant_header != r.variant_cards:
        v = f"{r.variant_header}? (my cards say {r.variant_cards})"
    blinds = f"{r.blinds[0]}/{r.blinds[1]}" if r.blinds else "?"
    pot = r.pot if r.pot is not None else "?"
    lines = [f"=== hand {r.hand_no or '?'} | {v} | blinds {blinds} | {len(r.players)} players"
             f" | {r.street} | pot {pot}   [{r.seconds:.2f}s {r.mode}]"]
    for p in r.players:
        mark = ">" if p is r.me else " "
        tags = ",".join(t for t in ("YOU", "D", "SB", "BB") if t in p.tags)
        cards = " ".join(c.code for c in p.cards) or ("(not visible)" if p is r.me else "-")
        lines.append(f" {mark} {p.name:<14} {('[' + tags + ']') if tags else '':<12} {p.stack:>6}  {cards}")
    lines.append(f"   board: {' '.join(c.code for c in r.board) or '-'}")
    return "\n".join(lines)