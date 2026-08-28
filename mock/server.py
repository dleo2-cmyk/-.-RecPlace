# -*- coding: utf-8 -*-
"""Мок открытого API платформы в объёме labs. Без зависимостей — только стандартная библиотека.

Запуск:  python3 mock/server.py            (порт 8787)
         python3 mock/server.py 9000

Контракт совпадает с prd-platform-labs-api.md. Когда появится настоящая ручка, меняется
только базовый URL — код продукта не правится.

Крайние случаи вызываются параметром ?state= — чтобы можно было нарисовать все состояния,
не ломая данные:
    ?state=empty    → 200 и пустой раздел, collected_at: null
    ?state=loading  → 202 и retry_after
    ?state=stale    → 200 и stale: true
    ?state=limit    → 429 и retry_after
    ?state=forbidden→ 403
"""
import json
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse, parse_qs

FIX = Path(__file__).resolve().parent.parent / "fixtures"
PREFIX = "/labs/v1"
# дата сбора — одна на все ответы, api.md обещает её в каждом
COLLECTED = "2026-08-20T09:00:00+03:00"


def load(name):
    return json.loads((FIX / f"{name}.json").read_text(encoding="utf-8"))


COMPANIES = load("companies")
REVIEWS = load("reviews")
VISIBILITY = load("visibility")
MARKET = load("market")
BY_ID = {c["id"]: c for c in COMPANIES}

try:
    PORTFOLIO = load("portfolio")   # портфель агентства и заявки, см. build_case_data.py
except FileNotFoundError:
    PORTFOLIO = {"clients": [], "leads": []}

MESSAGES = {
    403: "ключ не даёт доступа к этой компании: песочница ограничена тестовыми id",
    429: "лимит запросов на сегодня исчерпан, повторите через {n} секунд",
    202: "данные собираются, повторите через {n} секунд",
}


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *args):
        sys.stderr.write("mock %s\n" % (fmt % args))

    def _send(self, code, payload):
        body = json.dumps(payload, ensure_ascii=False, indent=2).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        self.wfile.write(body)

    def _error(self, code, retry=None):
        msg = MESSAGES.get(code, "ошибка")
        if retry:
            msg = msg.format(n=retry)
        payload = {"error": msg}
        if retry:
            payload["retry_after"] = retry
        self._send(code, payload)

    def do_GET(self):
        u = urlparse(self.path)
        q = parse_qs(u.query)
        state = (q.get("state") or [""])[0]
        parts = [p for p in u.path.split("/") if p]

        if not u.path.startswith(PREFIX):
            return self._send(404, {"error": "нет такой ручки, префикс /labs/v1"})

        if state == "forbidden":
            return self._error(403)
        if state == "limit":
            return self._error(429, retry=3600)
        if state == "loading":
            return self._error(202, retry=15)

        tail = parts[2:]  # labs, v1, ...

        # GET /labs/v1/clients — портфель агентства (то же, что в clients.csv)
        if tail == ["clients"]:
            if state == "empty":
                return self._send(200, {"items": [], "total": 0, "collected_at": None})
            items = PORTFOLIO["clients"]
            mgr = (q.get("manager") or [None])[0]
            if mgr:
                items = [c for c in items if c["manager"] == mgr]
            return self._send(200, {"items": items, "total": len(items),
                                    "collected_at": COLLECTED})

        # GET /labs/v1/leads?client_id=cl-01 — заявки (то же, что в leads.csv)
        if tail == ["leads"]:
            if state == "empty":
                return self._send(200, {"items": [], "total": 0, "collected_at": None})
            items = PORTFOLIO["leads"]
            cid = (q.get("client_id") or [None])[0]
            if cid:
                items = [l for l in items if l["client_id"] == cid]
            limit = int((q.get("limit") or ["500"])[0])
            return self._send(200, {"items": items[:limit], "total": len(items),
                                    "collected_at": COLLECTED})

        # GET /labs/v1/history/{client_id} — присутствие на старте работ и сейчас
        if len(tail) == 2 and tail[0] == "history":
            h = PORTFOLIO.get("history", {}).get(tail[1])
            if not h:
                return self._error(403)
            if state == "empty":
                return self._send(200, {"before": None, "after": None, "collected_at": None})
            return self._send(200, dict(h, collected_at=COLLECTED))

        # GET /labs/v1/company — список песочницы
        if tail == ["company"]:
            return self._send(200, {"items": COMPANIES, "collected_at": COMPANIES[0]["collected_at"]})

        if len(tail) >= 2 and tail[0] == "company":
            cid = tail[1]
            if cid not in BY_ID:
                return self._error(403)  # вне песочницы — сразу видно, что вышел за границу
            section = tail[2] if len(tail) > 2 else None

            if section is None:
                data = dict(BY_ID[cid])
            elif section == "reviews":
                data = dict(REVIEWS[cid])
                if state == "empty":
                    data = {"average_rating": None, "distribution": {}, "positive": 0,
                            "neutral": 0, "negative": 0, "not_answered": 0,
                            "sample_positive": None, "sample_negative": None,
                            "summary": None, "swot": {}, "collected_at": None}
            elif section == "visibility":
                data = dict(VISIBILITY[cid])
                if state == "empty":
                    data = {"top10": 0, "top11_20": 0, "outside_top20": 0,
                            "share_in_top10_percent": 0, "leader_top10": 0,
                            "samples": [], "collected_at": None}
            elif section == "market":
                data = dict(MARKET[cid])
            elif section == "competitors":
                limit = int((q.get("limit") or ["3"])[0])
                others = [c for c in COMPANIES if c["id"] != cid][:limit]
                data = {"items": others, "collected_at": COMPANIES[0]["collected_at"]}
            else:
                return self._send(404, {"error": f"нет раздела «{section}»"})

            if state == "stale":
                data["stale"] = True
            return self._send(200, data)

        return self._send(404, {"error": "нет такой ручки, см. api.md"})


def main():
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8787
    print(f"мок API поднят: http://127.0.0.1:{port}{PREFIX}/company")
    print(f"компании в песочнице: {', '.join(BY_ID)}")
    ThreadingHTTPServer(("127.0.0.1", port), Handler).serve_forever()


if __name__ == "__main__":
    main()
