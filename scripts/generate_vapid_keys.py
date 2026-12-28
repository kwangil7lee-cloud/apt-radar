#!/usr/bin/env python3
"""VAPID 키 한 쌍 생성 (P-256 · base64url) — 내집컷 웹 푸시 Cloudflare 환경변수용.

출력값 3줄을 Cloudflare Pages(프로젝트 apt-radar) → 설정 → 환경 변수 · 바인딩에 넣는다.
  - VAPID_PUBLIC_KEY   : 일반 변수로 두어도 된다(공개 정보).
  - VAPID_PRIVATE_KEY  : 반드시 Secret(암호화) 으로 저장한다. 코드·Git·메시지에 남기지 않는다.
  - VAPID_SUBJECT      : mailto:본인메일 또는 https://apt-radar-5gh.pages.dev

실행
  python3 scripts/generate_vapid_keys.py
  python3 scripts/generate_vapid_keys.py --subject mailto:me@example.com
"""
import argparse
import base64

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec


def b64url(raw):
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def generate():
    priv = ec.generate_private_key(ec.SECP256R1())
    d = priv.private_numbers().private_value.to_bytes(32, "big")
    pub = priv.public_key().public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)
    return b64url(pub), b64url(d)


def main(argv=None):
    ap = argparse.ArgumentParser(description="VAPID(P-256) 키 한 쌍 생성")
    ap.add_argument("--subject", default="mailto:kwangil7.lee@gmail.com", help="VAPID_SUBJECT (mailto: 또는 https://)")
    args = ap.parse_args(argv)
    pub, priv = generate()
    print("VAPID_PUBLIC_KEY=%s" % pub)
    print("VAPID_PRIVATE_KEY=%s" % priv)
    print("VAPID_SUBJECT=%s" % args.subject)
    print("", )
    print("# VAPID_PRIVATE_KEY 는 Cloudflare Secret 으로만 저장하세요. 이 화면을 Git·메신저에 남기지 마세요.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
