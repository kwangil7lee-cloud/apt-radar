"""내집컷 인증 이메일 기반 계정 통합(Account Linking) 테스트.

실행: python3 -m unittest tests.test_auth_linking -v  (저장소 루트에서)

- 카카오(인증 이메일) 가입 + 데이터 저장(닉네임·관심단지·임장) → 구글(같은 인증 이메일) 로그인 시
  동일 canonical userId · 동일 데이터 조회 · 같은 레코드에 저장 검증
- 반대 순서(구글 인증 이메일 → 카카오 같은 인증 이메일) 검증
- 이미 분리된 두 계정(kakao 데이터 풍부, google 별도)을 어느 순서로 로그인해도 데이터 손실 0건 + 풍부한 계정 우선
- 보안: 미인증 이메일(email_verified:false / "true" 문자열 / is_email_valid:false / is_email_verified:false /
  누락)은 절대 다른 계정과 병합하지 않는다 · 원문 이메일은 KV·토큰·응답에 남지 않는다
- 기존 세션 쿠키(e 클레임 없는 예전 형식)·기존 레코드 마이그레이션 호환
- 회원 탈퇴 시 canonical 레코드 + 연결 레코드·별칭 + 이메일 인덱스 삭제
- KV 쓰기 실패에도 로그인은 계속
"""
import hashlib
import hmac as hmac_lib
import json
import os
import sys
import unittest
import urllib.parse

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

from tests.test_auth_sync import (  # noqa: E402
    FULL_ENV,
    GOOGLE_ID,
    PRIMARY,
    ROUTES,
    SECRET,
    _b64url,
    expected_hash_id,
    make_id_token,
    parse_cookie,
    run_auth,
    session_payload,
)

try:
    import quickjs  # type: ignore
except Exception:  # pragma: no cover
    quickjs = None

RAW_EMAIL = "  GwangIl.Lee@Example.com  "
NORM_EMAIL = "gwangil.lee@example.com"
EMAIL_HASH = hashlib.sha256(NORM_EMAIL.encode("utf-8")).hexdigest()
KAKAO_RAW_ID = "99887766"
GOOGLE_RAW_ID = "10987654321"
HK = expected_hash_id("kakao", KAKAO_RAW_ID)
HG = expected_hash_id("google", GOOGLE_RAW_ID)
NOW_MS = 1798336000000
NOW_SEC = NOW_MS // 1000

SAVED = {
    "condition": {"mode": "LIVE", "reg": "BUSAN", "cash": 30000, "inc": 5000},
    "savedSnapshot": {
        "v": 2,
        "cond": {"mode": "LIVE", "reg": "BUSAN", "cash": 30000},
        "savedAt": "2026-12-28T01:00:00.000Z",
        "items": {"16117": 28500},
    },
    "watchlist": ["16117", "22222"],
    "imjang": {"16117": {"saved": True, "memo": "주차 확인", "checks": {"05": "좋음"}}},
}


def kakao_routes(uid=KAKAO_RAW_ID, nickname="  광일이  ", email=RAW_EMAIL, include_email=True, valid=True, verified=True):
    acct = {"profile": {"nickname": nickname}}
    if include_email:
        acct["email"] = email
        if valid is not None:
            acct["is_email_valid"] = valid
        if verified is not None:
            acct["is_email_verified"] = verified
    return {
        "https://kauth.kakao.com/oauth/token": {"status": 200, "body": {"access_token": "kakao-access-token-SECRET"}},
        "https://kapi.kakao.com/v2/user/me": {"status": 200, "body": {"id": int(uid) if str(uid).isdigit() else uid, "kakao_account": acct}},
    }


def google_routes(sub=GOOGLE_RAW_ID, email=NORM_EMAIL, include_email=True, email_verified=True, name=None, use_userinfo=False):
    if use_userinfo:
        body = {"sub": sub}
        if include_email:
            body["email"] = email
            if email_verified is not None:
                body["email_verified"] = email_verified
        if name is not None:
            body["name"] = name
        return {
            "https://oauth2.googleapis.com/token": {"status": 200, "body": {"access_token": "google-access-token-SECRET"}},
            "https://openidconnect.googleapis.com/v1/userinfo": {"status": 200, "body": body},
        }
    claims = {"iss": "https://accounts.google.com", "aud": GOOGLE_ID, "sub": sub, "iat": NOW_SEC, "exp": NOW_SEC + 3600}
    if name is not None:
        claims["name"] = name
    if include_email:
        claims["email"] = email
        if email_verified is not None:
            claims["email_verified"] = email_verified
    jwt = make_id_token(claims)
    return {"https://oauth2.googleapis.com/token": {"status": 200, "body": {"id_token": jwt, "access_token": "google-access-token-SECRET"}}}


def _do_login(provider, routes, seed=None, env=None, kv_fail=None, kv=True):
    env = env or FULL_ENV
    start = run_auth(ROUTES[provider][0][1], env=env, url=PRIMARY + "/api/auth/" + provider + "/start", seed=seed)
    qs = urllib.parse.parse_qs(urllib.parse.urlparse(start["location"]).query)
    state = qs["state"][0]
    state_val, _ = parse_cookie(start["setCookie"], "naejipcut_oauth_state")
    cb = run_auth(
        ROUTES[provider][1][1],
        env=env,
        url=PRIMARY + "/api/auth/" + provider + "/callback?code=auth-code-123&state=" + state,
        headers={"cookie": "naejipcut_oauth_state=" + state_val},
        routes=routes,
        seed=seed,
        kv_fail=bool(kv_fail),
        kv=kv,
    )
    token, _ = parse_cookie(cb["setCookie"], "naejipcut_session")
    return token, cb


def kakao_login(seed=None, **kw):
    kv_fail = kw.pop("kv_fail", None)
    kv = kw.pop("kv", True)
    return _do_login("kakao", kakao_routes(**kw), seed=seed, kv_fail=kv_fail, kv=kv)


def google_login(seed=None, **kw):
    kv_fail = kw.pop("kv_fail", None)
    kv = kw.pop("kv", True)
    return _do_login("google", google_routes(**kw), seed=seed, kv_fail=kv_fail, kv=kv)


def call_me(token, seed=None, env=None):
    return run_auth("handleMe(request, env)", env=env or FULL_ENV, url=PRIMARY + "/api/auth/me", headers={"cookie": "naejipcut_session=" + token}, seed=seed)


def sync_get(token, seed=None):
    return run_auth("handleSync(request, env)", method="GET", env=FULL_ENV, url=PRIMARY + "/api/me/sync", headers={"cookie": "naejipcut_session=" + token}, seed=seed)


def sync_post(token, body, seed=None):
    return run_auth(
        "handleSync(request, env)",
        method="POST",
        env=FULL_ENV,
        url=PRIMARY + "/api/me/sync",
        headers={"origin": PRIMARY, "cookie": "naejipcut_session=" + token},
        body=body if isinstance(body, str) else json.dumps(body, ensure_ascii=False),
        seed=seed,
    )


def nickname_post(token, nickname, seed=None):
    return run_auth(
        "handleNickname(request, env)",
        method="POST",
        env=FULL_ENV,
        url=PRIMARY + "/api/auth/nickname",
        headers={"origin": PRIMARY, "cookie": "naejipcut_session=" + token},
        body=json.dumps({"nickname": nickname}, ensure_ascii=False),
        seed=seed,
    )


def delete_account(token, seed=None):
    return run_auth(
        "handleDeleteAccount(request, env)",
        method="DELETE",
        env=FULL_ENV,
        url=PRIMARY + "/api/auth/account",
        headers={"origin": PRIMARY, "cookie": "naejipcut_session=" + token},
        seed=seed,
    )


def sign_session(provider, hash_id, nickname="", email_hash=None, iat=NOW_SEC, exp=None):
    payload = {"v": 1, "p": provider, "u": hash_id, "n": nickname, "iat": iat, "exp": exp if exp is not None else iat + 90 * 86400}
    if email_hash is not None:
        payload["e"] = email_hash
    body = _b64url(json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8"))
    sig = _b64url(hmac_lib.new(SECRET.encode("utf-8"), ("naejipcut-session.v1." + body).encode("utf-8"), hashlib.sha256).digest())
    return "v1." + body + "." + sig


def assert_no_raw_email(testcase, blob):
    low = blob.lower()
    testcase.assertNotIn("gwangil.lee@example.com", low)
    testcase.assertNotIn("gwangillee", low.replace(".", ""))


@unittest.skipIf(quickjs is None, "quickjs 없음")
class EmailAccountLinkingTest(unittest.TestCase):
    def _linked_state_kakao_first(self):
        """카카오(인증 이메일) 로그인 → 닉네임·데이터 저장 → 구글(같은 인증 이메일) 로그인."""
        token_k, cb_k = kakao_login(email=RAW_EMAIL, nickname="  광일이  ")
        seed = cb_k["store"]
        seed = nickname_post(token_k, "직노", seed=seed)["store"]
        seed = sync_post(token_k, SAVED, seed=seed)["store"]
        token_g, cb_g = google_login(seed=seed, email=NORM_EMAIL, email_verified=True)
        return cb_g["store"], token_k, token_g

    # ── 1) 카카오(인증 이메일) → 구글(같은 인증 이메일) ───────────────────────

    def test_kakao_then_google_verified_email_links_and_shares_data(self):
        token_k, cb_k = kakao_login(email=RAW_EMAIL, nickname="  광일이  ")
        self.assertEqual(cb_k["location"], PRIMARY + "/?auth=ok")
        seed1 = cb_k["store"]
        idx_key = "auth:email:" + EMAIL_HASH
        self.assertIn(idx_key, seed1)
        idx = json.loads(seed1[idx_key])
        self.assertEqual(idx["userId"], "kakao:" + HK)
        self.assertEqual(idx["linkedProviders"], ["kakao"])
        self.assertEqual(idx["accounts"], {"kakao": HK})
        # 원문 이메일은 KV·세션 토큰 어디에도 저장하지 않는다
        assert_no_raw_email(self, json.dumps(seed1, ensure_ascii=False))
        payload = session_payload(token_k)
        self.assertEqual(payload["e"], EMAIL_HASH)
        self.assertNotIn("@", token_k)
        assert_no_raw_email(self, token_k)
        # 토큰 교환 응답에도 원문 이메일이 없다
        self.assertNotIn(NORM_EMAIL, json.dumps(cb_k["body"] or {}, ensure_ascii=False))

        # 닉네임 + 데이터 저장(관심단지·임장·조건)
        nick = nickname_post(token_k, "직노", seed=seed1)
        self.assertEqual(nick["status"], 200)
        seed2 = nick["store"]
        res = sync_post(token_k, SAVED, seed=seed2)
        self.assertEqual(res["status"], 200)
        seed3 = res["store"]
        rec_k = json.loads(seed3["user:kakao:" + HK])
        self.assertEqual(rec_k["watchlist"], SAVED["watchlist"])
        self.assertEqual(rec_k["imjang"], SAVED["imjang"])
        self.assertEqual(rec_k["customNickname"], "직노")
        self.assertEqual(rec_k["emailHash"], EMAIL_HASH)
        self.assertTrue(rec_k["emailVerified"] is True)

        # 구글(같은 인증 이메일, 소문자 정규화) 로그인 → 같은 canonical 로 연결
        token_g, cb_g = google_login(seed=seed3, email=NORM_EMAIL, email_verified=True)
        self.assertEqual(cb_g["location"], PRIMARY + "/?auth=ok")
        seed4 = cb_g["store"]
        self.assertNotIn("user:google:" + HG, seed4)  # 빈 google 레코드는 만들지 않는다
        alias = json.loads(seed4["auth:link:google:" + HG])
        self.assertEqual(alias["userId"], "kakao:" + HK)
        idx2 = json.loads(seed4[idx_key])
        self.assertEqual(idx2["userId"], "kakao:" + HK)
        self.assertEqual(idx2["linkedProviders"], ["kakao", "google"])
        self.assertEqual(idx2["accounts"], {"kakao": HK, "google": HG})
        rec_after = json.loads(seed4["user:kakao:" + HK])
        for field in ["condition", "savedSnapshot", "watchlist", "imjang", "customNickname"]:
            self.assertEqual(rec_after[field], rec_k[field], field)
        assert_no_raw_email(self, json.dumps(seed4, ensure_ascii=False))

        # /api/auth/me — 두 세션 모두 같은 canonical userId
        me_k = call_me(token_k, seed=seed4)["body"]
        me_g = call_me(token_g, seed=seed4)["body"]
        self.assertEqual(me_k["loggedIn"], True)
        self.assertEqual(me_g["loggedIn"], True)
        self.assertEqual(me_k["userKey"], "kakao:" + HK)
        self.assertEqual(me_g["userKey"], "kakao:" + HK)
        self.assertEqual(me_k["provider"], "kakao")
        self.assertEqual(me_g["provider"], "google")
        self.assertEqual(me_k["nickname"], "직노")
        self.assertEqual(me_g["nickname"], "직노")
        self.assertEqual(me_k["linkedProviders"], ["kakao", "google"])
        self.assertEqual(me_g["linkedProviders"], ["kakao", "google"])

        # 구글 세션으로 /api/me/sync GET → 카카오에서 저장한 동일 데이터 조회
        got = sync_get(token_g, seed=seed4)["body"]
        self.assertTrue(got["hasData"])
        self.assertEqual(got["data"]["condition"], SAVED["condition"])
        self.assertEqual(got["data"]["savedSnapshot"], SAVED["savedSnapshot"])
        self.assertEqual(got["data"]["watchlist"], SAVED["watchlist"])
        self.assertEqual(got["data"]["imjang"], SAVED["imjang"])

        # 구글 세션으로 저장 → canonical(kakao) 레코드 갱신, google 레코드 새로 생기지 않음
        nxt = dict(SAVED, watchlist=SAVED["watchlist"] + ["33333"])
        res2 = sync_post(token_g, nxt, seed=seed4)
        self.assertEqual(res2["status"], 200)
        seed5 = res2["store"]
        self.assertNotIn("user:google:" + HG, seed5)
        rec5 = json.loads(seed5["user:kakao:" + HK])
        self.assertEqual(rec5["watchlist"], ["16117", "22222", "33333"])
        self.assertEqual(rec5["customNickname"], "직노")
        self.assertEqual(rec5["emailHash"], EMAIL_HASH)
        self.assertEqual(rec5["provider"], "kakao")
        got_k = sync_get(token_k, seed=seed5)["body"]
        self.assertEqual(got_k["data"]["watchlist"], ["16117", "22222", "33333"])

        # 구글 세션으로 닉네임 저장 → canonical 레코드에 저장, 카카오 세션에도 반영
        nick2 = nickname_post(token_g, "이광일", seed=seed5)
        self.assertEqual(nick2["status"], 200)
        rec6 = json.loads(nick2["store"]["user:kakao:" + HK])
        self.assertEqual(rec6["customNickname"], "이광일")
        self.assertEqual(rec6["watchlist"], ["16117", "22222", "33333"])
        self.assertEqual(call_me(token_g, seed=nick2["store"])["body"]["nickname"], "이광일")
        self.assertEqual(call_me(token_k, seed=nick2["store"])["body"]["nickname"], "이광일")

    # ── 2) 구글(인증 이메일) → 카카오(같은 인증 이메일) ───────────────────────

    def test_google_then_kakao_verified_email_links_and_shares_data(self):
        token_g, cb_g = google_login(email=NORM_EMAIL, email_verified=True)
        self.assertEqual(cb_g["location"], PRIMARY + "/?auth=ok")
        seed1 = cb_g["store"]
        idx_key = "auth:email:" + EMAIL_HASH
        self.assertEqual(json.loads(seed1[idx_key])["userId"], "google:" + HG)
        seed2 = sync_post(token_g, SAVED, seed=seed1)["store"]
        self.assertEqual(session_payload(token_g)["u"], HG)
        self.assertEqual(session_payload(token_g)["e"], EMAIL_HASH)

        # 카카오(같은 인증 이메일, 대소문자 다름) 로그인
        token_k, cb_k = kakao_login(seed=seed2, email="Gwangil.Lee@example.com", valid=True, verified=True, nickname="광일이")
        self.assertEqual(cb_k["location"], PRIMARY + "/?auth=ok")
        seed3 = cb_k["store"]
        idx = json.loads(seed3[idx_key])
        self.assertEqual(idx["userId"], "google:" + HG)  # 데이터가 있는 구글 계정이 canonical 유지
        self.assertEqual(idx["linkedProviders"], ["kakao", "google"])
        self.assertEqual(idx["accounts"], {"kakao": HK, "google": HG})
        self.assertEqual(json.loads(seed3["auth:link:kakao:" + HK])["userId"], "google:" + HG)
        self.assertNotIn("auth:link:google:" + HG, seed3)
        self.assertNotIn("user:kakao:" + HK, seed3)
        rec = json.loads(seed3["user:google:" + HG])
        self.assertEqual(rec["nickname"], "광일이")  # 비어 있던 닉네임을 카카오 닉네임으로 보충
        self.assertEqual(rec["watchlist"], SAVED["watchlist"])
        self.assertEqual(rec["condition"], SAVED["condition"])
        self.assertEqual(rec["imjang"], SAVED["imjang"])
        self.assertEqual(rec["emailHash"], EMAIL_HASH)

        me_k = call_me(token_k, seed=seed3)["body"]
        me_g = call_me(token_g, seed=seed3)["body"]
        self.assertEqual(me_k["userKey"], "google:" + HG)
        self.assertEqual(me_g["userKey"], "google:" + HG)
        self.assertEqual(me_k["provider"], "kakao")
        self.assertEqual(me_g["provider"], "google")
        self.assertEqual(me_k["nickname"], "광일이")
        self.assertEqual(me_g["nickname"], "광일이")
        self.assertEqual(me_k["linkedProviders"], ["kakao", "google"])
        self.assertEqual(me_g["linkedProviders"], ["kakao", "google"])

        # 카카오 세션으로 /api/me/sync GET → 구글에서 저장한 동일 데이터 조회
        got = sync_get(token_k, seed=seed3)["body"]
        self.assertTrue(got["hasData"])
        self.assertEqual(got["data"]["condition"], SAVED["condition"])
        self.assertEqual(got["data"]["savedSnapshot"], SAVED["savedSnapshot"])
        self.assertEqual(got["data"]["watchlist"], SAVED["watchlist"])
        self.assertEqual(got["data"]["imjang"], SAVED["imjang"])

        # 카카오 세션으로 저장 → canonical(google) 레코드 갱신, kakao 레코드 새로 생기지 않음
        res2 = sync_post(token_k, dict(SAVED, watchlist=["99999"]), seed=seed3)
        self.assertEqual(res2["status"], 200)
        st = res2["store"]
        self.assertNotIn("user:kakao:" + HK, st)
        rec2 = json.loads(st["user:google:" + HG])
        self.assertEqual(rec2["watchlist"], ["99999"])
        self.assertEqual(rec2["nickname"], "광일이")
        self.assertEqual(rec2["emailHash"], EMAIL_HASH)
        self.assertEqual(sync_get(token_g, seed=st)["body"]["data"]["watchlist"], ["99999"])

    # ── 3) 이미 분리된 두 계정(카카오 데이터 풍부, 구글 별도) 통합 — 데이터 손실 0 ──

    def _split_seed(self):
        kakao_rec = {
            "v": 1,
            "provider": "kakao",
            "nickname": "광일이",
            "customNickname": "직노",
            "createdAt": "2026-12-27T09:00:00.000Z",
            "updatedAt": "2026-12-27T10:00:00.000Z",
            "condition": {"cash": 30000, "reg": "BUSAN"},
            "savedSnapshot": None,
            "watchlist": ["16117", "22222"],
            "imjang": {"16117": {"saved": True, "memo": "카카오 메모"}},
        }
        google_rec = {
            "v": 1,
            "provider": "google",
            "nickname": "",
            "createdAt": "2026-12-27T08:00:00.000Z",
            "updatedAt": "2026-12-27T11:00:00.000Z",
            "condition": None,
            "savedSnapshot": {"cond": {"cash": 50000}, "savedAt": "2026-12-27T11:00:00.000Z", "items": {"99999": 10000}},
            "watchlist": ["22222", "33333"],
            "imjang": {"99999": {"saved": True, "memo": "구글 메모"}},
        }
        seed = {
            "user:kakao:" + HK: json.dumps(kakao_rec, ensure_ascii=False),
            "user:google:" + HG: json.dumps(google_rec, ensure_ascii=False),
            "fb:2026-12-27:1_aa": "{}",
        }
        return seed, kakao_rec, google_rec

    def _assert_lossless_merged(self, st):
        self.assertNotIn("user:google:" + HG, st)  # 합친 뒤 옛 google 레코드는 삭제
        rec = json.loads(st["user:kakao:" + HK])
        self.assertEqual(rec["v"], 1)
        self.assertEqual(rec["provider"], "kakao")
        # 풍부한 카카오 계정이 canonical 이 된다
        self.assertEqual(st["auth:email:" + EMAIL_HASH] and json.loads(st["auth:email:" + EMAIL_HASH])["userId"], "kakao:" + HK)
        self.assertEqual(json.loads(st["auth:link:google:" + HG])["userId"], "kakao:" + HK)
        self.assertNotIn("auth:link:kakao:" + HK, st)
        idx = json.loads(st["auth:email:" + EMAIL_HASH])
        self.assertEqual(idx["linkedProviders"], ["kakao", "google"])
        self.assertEqual(idx["accounts"], {"kakao": HK, "google": HG})
        # 데이터 손실 0: 관심 단지·임장은 합집합, 비어 있던 필드는 상대 값으로 채움
        self.assertEqual(rec["nickname"], "광일이")
        self.assertEqual(rec["customNickname"], "직노")
        self.assertEqual(rec["condition"], {"cash": 30000, "reg": "BUSAN"})
        self.assertEqual(rec["savedSnapshot"], {"cond": {"cash": 50000}, "savedAt": "2026-12-27T11:00:00.000Z", "items": {"99999": 10000}})
        self.assertEqual(rec["watchlist"], ["16117", "22222", "33333"])
        self.assertEqual(rec["imjang"], {
            "16117": {"saved": True, "memo": "카카오 메모"},
            "99999": {"saved": True, "memo": "구글 메모"},
        })
        self.assertEqual(rec["createdAt"], "2026-12-27T08:00:00.000Z")
        self.assertEqual(rec["emailHash"], EMAIL_HASH)
        self.assertTrue(rec["emailVerified"] is True)
        # 원문 이메일 없음 + 다른 데이터 보존
        assert_no_raw_email(self, json.dumps(st, ensure_ascii=False))
        self.assertIn("fb:2026-12-27:1_aa", st)
        return rec

    def test_split_accounts_google_first_then_kakao_swaps_to_rich_canonical_lossless(self):
        seed, _, _ = self._split_seed()
        # 구글 먼저 로그인 → 아직 인덱스가 없으니 구글이 잠시 canonical
        token_g, cb_g = google_login(seed=seed, email=NORM_EMAIL, email_verified=True)
        seed1 = cb_g["store"]
        idx1 = json.loads(seed1["auth:email:" + EMAIL_HASH])
        self.assertEqual(idx1["userId"], "google:" + HG)
        self.assertEqual(idx1["linkedProviders"], ["google"])
        rec_g = json.loads(seed1["user:google:" + HG])
        self.assertEqual(rec_g["emailHash"], EMAIL_HASH)
        self.assertEqual(rec_g["createdAt"], "2026-12-27T08:00:00.000Z")
        self.assertEqual(rec_g["watchlist"], ["22222", "33333"])
        # 이어서 카카오(같은 인증 이메일) 로그인 → 더 풍부한 카카오가 canonical 로
        token_k, cb_k = kakao_login(seed=seed1, email=RAW_EMAIL, nickname="광일이")
        seed2 = cb_k["store"]
        self._assert_lossless_merged(seed2)
        # 두 세션 모두 같은 canonical userId
        me_g = call_me(token_g, seed=seed2)["body"]
        me_k = call_me(token_k, seed=seed2)["body"]
        self.assertEqual(me_g["userKey"], "kakao:" + HK)
        self.assertEqual(me_k["userKey"], "kakao:" + HK)
        self.assertEqual(me_g["linkedProviders"], ["kakao", "google"])
        self.assertEqual(me_g["nickname"], "직노")
        # 구글 세션으로도 합쳐진 데이터 전부 조회
        got = sync_get(token_g, seed=seed2)["body"]
        self.assertTrue(got["hasData"])
        self.assertEqual(got["data"]["watchlist"], ["16117", "22222", "33333"])
        self.assertEqual(got["data"]["condition"], {"cash": 30000, "reg": "BUSAN"})
        self.assertEqual(got["data"]["savedSnapshot"]["items"], {"99999": 10000})
        self.assertEqual(set(got["data"]["imjang"].keys()), {"16117", "99999"})

    def test_split_accounts_kakao_first_then_google_merges_into_kakao_lossless(self):
        seed, _, _ = self._split_seed()
        token_k, cb_k = kakao_login(seed=seed, email=RAW_EMAIL, nickname="광일이")
        seed1 = cb_k["store"]
        idx1 = json.loads(seed1["auth:email:" + EMAIL_HASH])
        self.assertEqual(idx1["userId"], "kakao:" + HK)
        self.assertEqual(idx1["linkedProviders"], ["kakao"])
        # 기존 구글 레코드는 아직 남아 있다
        self.assertIn("user:google:" + HG, seed1)
        token_g, cb_g = google_login(seed=seed1, email=NORM_EMAIL, email_verified=True)
        seed2 = cb_g["store"]
        self._assert_lossless_merged(seed2)
        me_g = call_me(token_g, seed=seed2)["body"]
        me_k = call_me(token_k, seed=seed2)["body"]
        self.assertEqual(me_g["userKey"], "kakao:" + HK)
        self.assertEqual(me_k["userKey"], "kakao:" + HK)
        self.assertEqual(me_g["linkedProviders"], ["kakao", "google"])
        got = sync_get(token_g, seed=seed2)["body"]
        self.assertEqual(got["data"]["watchlist"], ["16117", "22222", "33333"])
        self.assertEqual(set(got["data"]["imjang"].keys()), {"16117", "99999"})

    # ── 4) 보안: 미인증·누락 이메일은 절대 병합하지 않는다 ─────────────────────

    def test_unverified_email_never_links_either_provider(self):
        token_k, cb_k = kakao_login(email=NORM_EMAIL, valid=True, verified=True, nickname="광일이")
        seed1 = sync_post(token_k, SAVED, seed=cb_k["store"])["store"]
        idx_key = "auth:email:" + EMAIL_HASH
        self.assertEqual(json.loads(seed1[idx_key])["userId"], "kakao:" + HK)

        # 1) 구글 email_verified:false + 같은 이메일 → 병합 금지, KV 무변경, 독립 계정
        token_g, cb_g = google_login(seed=seed1, email=NORM_EMAIL, email_verified=False)
        self.assertEqual(cb_g["location"], PRIMARY + "/?auth=ok")
        self.assertEqual(cb_g["store"], seed1)
        self.assertNotIn("auth:link:google:" + HG, cb_g["store"])
        self.assertEqual(json.loads(cb_g["store"][idx_key])["linkedProviders"], ["kakao"])
        self.assertNotIn("e", session_payload(token_g))
        me_g = call_me(token_g, seed=seed1)["body"]
        self.assertEqual(me_g["userKey"], "google:" + HG)
        self.assertEqual(me_g["provider"], "google")
        self.assertEqual(me_g["linkedProviders"], ["google"])
        self.assertEqual(sync_get(token_g, seed=seed1)["body"]["hasData"], False)

        # 2) email_verified 가 문자열 "true" 여도 인증으로 치지 않는다(boolean true 만)
        token_g2, cb_g2 = google_login(seed=seed1, email=NORM_EMAIL, email_verified="true", sub="555000111")
        hg2 = expected_hash_id("google", "555000111")
        self.assertEqual(cb_g2["store"], seed1)
        self.assertEqual(call_me(token_g2, seed=seed1)["body"]["userKey"], "google:" + hg2)
        self.assertEqual(sync_get(token_g2, seed=seed1)["body"]["hasData"], False)

        # 3) 반대 방향: 구글 인증 이메일 계정 + 데이터 → 카카오 is_email_valid/is_email_verified 거짓
        token_g3, cb_g3 = google_login(email=NORM_EMAIL, email_verified=True)
        seed3 = sync_post(token_g3, SAVED, seed=cb_g3["store"])["store"]
        for uid, (valid, verified) in [
            ("12345678", (True, False)),
            ("12345679", (False, True)),
            ("12345680", (False, False)),
        ]:
            token_k2, cb_k2 = kakao_login(seed=seed3, email=NORM_EMAIL, valid=valid, verified=verified, uid=uid)
            hk2 = expected_hash_id("kakao", uid)
            self.assertEqual(cb_k2["store"], seed3, (valid, verified))
            self.assertEqual(json.loads(cb_k2["store"][idx_key])["userId"], "google:" + HG)
            self.assertNotIn("auth:link:kakao:" + hk2, cb_k2["store"])
            self.assertEqual(call_me(token_k2, seed=seed3)["body"]["userKey"], "kakao:" + hk2)
            self.assertEqual(sync_get(token_k2, seed=seed3)["body"]["hasData"], False)

        # 4) 이메일 누락 → 독립 계정(기존과 동일)
        token_g4, cb_g4 = google_login(seed=seed3, include_email=False, sub="777777777")
        hg4 = expected_hash_id("google", "777777777")
        self.assertEqual(cb_g4["store"], seed3)
        self.assertEqual(call_me(token_g4, seed=seed3)["body"]["userKey"], "google:" + hg4)
        token_k3, cb_k3 = kakao_login(seed=seed3, include_email=False, uid="23456789")
        self.assertEqual(cb_k3["store"], seed3)
        self.assertEqual(call_me(token_k3, seed=seed3)["body"]["userKey"], "kakao:" + expected_hash_id("kakao", "23456789"))

        # 5) 미인증 이메일 + 이미 분리된 별도 구글 레코드가 있어도 합치지 않는다
        seed4 = dict(seed3)
        seed4["user:google:" + HG] = json.dumps({"v": 1, "provider": "google", "watchlist": ["G1"]})
        token_k4, cb_k4 = kakao_login(seed=seed4, email=NORM_EMAIL, valid=True, verified=False, uid="34567890")
        hk4 = expected_hash_id("kakao", "34567890")
        self.assertEqual(cb_k4["store"], seed4)
        self.assertEqual(call_me(token_k4, seed=seed4)["body"]["userKey"], "kakao:" + hk4)
        # 기존 구글 레코드는 그대로 남고, 새 카카오 계정과 합쳐지지 않는다
        self.assertIn("user:google:" + HG, cb_k4["store"])
        self.assertNotIn("auth:link:kakao:" + hk4, cb_k4["store"])
        self.assertEqual(call_me(token_g3, seed=cb_k4["store"])["body"]["userKey"], "google:" + HG)

    def test_google_userinfo_fallback_checks_email_verified_strictly(self):
        token1, cb1 = google_login(use_userinfo=True, sub="888888888", email=NORM_EMAIL, email_verified=True)
        h1 = expected_hash_id("google", "888888888")
        self.assertEqual(json.loads(cb1["store"]["auth:email:" + EMAIL_HASH])["userId"], "google:" + h1)
        self.assertEqual(session_payload(token1)["e"], EMAIL_HASH)
        # userinfo 라도 email_verified:false 면 연결하지 않는다
        token2, cb2 = google_login(seed=cb1["store"], use_userinfo=True, sub="888888889", email=NORM_EMAIL, email_verified=False)
        self.assertEqual(cb2["store"], cb1["store"])
        self.assertEqual(session_payload(token2).get("e"), None)
        self.assertEqual(call_me(token2, seed=cb1["store"])["body"]["userKey"], "google:" + expected_hash_id("google", "888888889"))
        # email_verified 누락도 연결하지 않는다
        token3, cb3 = google_login(seed=cb1["store"], use_userinfo=True, sub="888888890", email=NORM_EMAIL, email_verified=None)
        self.assertEqual(cb3["store"], cb1["store"])
        self.assertEqual(session_payload(token3).get("e"), None)

    # ── 5) 기존 세션 쿠키·기존 레코드 호환(마이그레이션) ────────────────────────

    def test_prelink_session_cookie_without_email_claim_still_resolves_canonical(self):
        seed2, token_k, token_g = self._linked_state_kakao_first()
        # 예전 형식(e 클레임 없음)의 구글 세션 쿠키 — 깨지지 않고 canonical 을 봐야 한다
        old_google = sign_session("google", HG, nickname="", email_hash=None)
        me_old = call_me(old_google, seed=seed2)["body"]
        self.assertEqual(me_old["loggedIn"], True)
        self.assertEqual(me_old["provider"], "google")
        self.assertEqual(me_old["userKey"], "kakao:" + HK)
        self.assertEqual(me_old["nickname"], "직노")
        self.assertEqual(me_old["linkedProviders"], ["kakao", "google"])
        got = sync_get(old_google, seed=seed2)["body"]
        self.assertTrue(got["hasData"])
        self.assertEqual(got["data"]["watchlist"], SAVED["watchlist"])
        # 예전 형식(e 없음) 카카오 세션도 그대로 유효
        old_kakao = sign_session("kakao", HK, nickname="광일이", email_hash=None)
        self.assertEqual(call_me(old_kakao, seed=seed2)["body"]["userKey"], "kakao:" + HK)
        # 잘못된 e 클레임이 들어간 토큰은 거부
        bad = sign_session("kakao", HK, nickname="광일이", email_hash="not-a-hex-hash")
        self.assertEqual(call_me(bad, seed=seed2)["body"], {"loggedIn": False})
        # 만료된 예전 토큰은 거부
        expired = sign_session("kakao", HK, nickname="광일이", iat=NOW_SEC - 100, exp=NOW_SEC - 1)
        self.assertEqual(call_me(expired, seed=seed2)["body"], {"loggedIn": False})

    def test_legacy_record_with_verified_email_registers_index_and_drops_raw_email(self):
        legacy = {
            "v": 1,
            "provider": "kakao",
            "nickname": "광일이",
            "customNickname": "직노",
            "email": "GwangIl.Lee@example.com",
            "emailVerified": True,
            "condition": {"cash": 12345},
            "watchlist": ["16117"],
            "imjang": {"16117": {"memo": "옛 메모"}},
            "updatedAt": "2026-12-27T10:00:00.000Z",
        }
        seed = {"user:kakao:" + HK: json.dumps(legacy, ensure_ascii=False)}
        # 이번 로그인에서 제공자가 이메일을 아예 주지 않아도, 기존 레코드의 인증 이메일로 인덱스를 만든다
        token_k, cb_k = kakao_login(seed=seed, include_email=False, nickname="광일이")
        st = cb_k["store"]
        self.assertIn("auth:email:" + EMAIL_HASH, st)
        self.assertEqual(json.loads(st["auth:email:" + EMAIL_HASH])["userId"], "kakao:" + HK)
        rec = json.loads(st["user:kakao:" + HK])
        self.assertNotIn("email", rec)  # 원문 이메일 제거
        self.assertEqual(rec["emailHash"], EMAIL_HASH)
        self.assertTrue(rec["emailVerified"] is True)
        self.assertEqual(rec["condition"], {"cash": 12345})
        self.assertEqual(rec["watchlist"], ["16117"])
        self.assertEqual(rec["customNickname"], "직노")
        assert_no_raw_email(self, json.dumps(st, ensure_ascii=False))
        # 이어서 구글 같은 이메일 인증 로그인 → 자동 연결 + 데이터 유지
        token_g, cb_g = google_login(seed=st, email=NORM_EMAIL, email_verified=True)
        st2 = cb_g["store"]
        self.assertEqual(json.loads(st2["auth:link:google:" + HG])["userId"], "kakao:" + HK)
        rec2 = json.loads(st2["user:kakao:" + HK])
        self.assertEqual(rec2["condition"], {"cash": 12345})
        self.assertEqual(rec2["imjang"], {"16117": {"memo": "옛 메모"}})
        self.assertEqual(call_me(token_g, seed=st2)["body"]["userKey"], "kakao:" + HK)
        # sync POST 후에도 emailHash·emailVerified·createdAt 유지
        res = sync_post(token_g, {"watchlist": ["16117", "2"], "condition": {"cash": 12345}}, seed=st2)
        rec3 = json.loads(res["store"]["user:kakao:" + HK])
        self.assertEqual(rec3["emailHash"], EMAIL_HASH)
        self.assertTrue(rec3["emailVerified"] is True)
        self.assertEqual(rec3["watchlist"], ["16117", "2"])
        self.assertEqual(rec2["createdAt"], rec3["createdAt"])
        # 미인증 이메일이 들어 있는 기존 레코드는 인덱스에 등록하지 않는다
        bad_seed = {"user:google:" + HG: json.dumps({"v": 1, "provider": "google", "email": NORM_EMAIL, "emailVerified": False})}
        _, cb_bad = google_login(seed=bad_seed, include_email=False)
        self.assertEqual(cb_bad["store"], bad_seed)

    # ── 6) 회원 탈퇴 — 연결된 모든 데이터·인덱스 삭제 ─────────────────────────

    def test_delete_account_removes_linked_records_aliases_and_index(self):
        seed2, token_k, token_g = self._linked_state_kakao_first()
        seed_extra = dict(seed2)
        seed_extra["fb:2026-12-28:1_ab"] = "{}"
        # 연결된 구글 세션으로 탈퇴해도 canonical·별칭·인덱스를 모두 지운다
        res = delete_account(token_g, seed=seed_extra)
        self.assertEqual(res["status"], 200)
        self.assertEqual(res["body"], {"ok": True, "deleted": True})
        st = res["store"]
        self.assertNotIn("user:kakao:" + HK, st)
        self.assertNotIn("user:google:" + HG, st)
        self.assertNotIn("auth:link:google:" + HG, st)
        self.assertNotIn("auth:email:" + EMAIL_HASH, st)
        self.assertIn("fb:2026-12-28:1_ab", st)  # 다른 데이터는 건드리지 않는다
        val, line = parse_cookie(res["setCookie"], "naejipcut_session")
        self.assertEqual(val, "")
        self.assertIn("Max-Age=0", line)
        self.assertIn("HttpOnly", line)
        # canonical(카카오) 세션으로 탈퇴해도 같다
        res2 = delete_account(token_k, seed=seed2)
        self.assertEqual(res2["status"], 200)
        st2 = res2["store"]
        self.assertNotIn("user:kakao:" + HK, st2)
        self.assertNotIn("auth:link:google:" + HG, st2)
        self.assertNotIn("auth:email:" + EMAIL_HASH, st2)

    # ── 7) KV 실패에도 로그인은 계속 ─────────────────────────────────────────

    def test_kv_put_failure_does_not_break_login(self):
        token, cb = kakao_login(email=NORM_EMAIL, nickname="광일이", kv_fail=True)
        self.assertEqual(cb["location"], PRIMARY + "/?auth=ok")
        self.assertTrue(token and token.startswith("v1."))
        self.assertEqual(session_payload(token)["p"], "kakao")
        self.assertEqual(session_payload(token)["u"], HK)
        self.assertEqual(session_payload(token)["e"], EMAIL_HASH)
        self.assertEqual(cb["store"], {})
        # KV 가 없어도(KV 미바인딩) 로그인은 계속된다
        token2, cb2 = kakao_login(email=NORM_EMAIL, nickname="광일이", kv=False)
        self.assertEqual(cb2["location"], PRIMARY + "/?auth=ok")
        self.assertTrue(token2 and token2.startswith("v1."))
        self.assertEqual(session_payload(token2)["u"], HK)


if __name__ == "__main__":
    unittest.main()
