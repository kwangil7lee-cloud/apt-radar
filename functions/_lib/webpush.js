// 내집컷(apt-radar) 웹 푸시(VAPID + RFC 8291 aes128gcm) 공용 모듈 — Cloudflare Workers Web Crypto 전용
//
// - 서드파티 라이브러리 없이 crypto.subtle(ECDH P-256 · HMAC-SHA-256 · AES-GCM · ECDSA P-256)만으로
//   VAPID JWT(ES256) 서명과 RFC 8291 페이로드 암호화를 만든다.
// - VAPID 키 형식(둘 다 base64url, 패딩 없음):
//     VAPID_PUBLIC_KEY  65바이트 비압축 P-256 공개키(0x04 || X || Y) — 브라우저 applicationServerKey 와 같은 형식
//     VAPID_PRIVATE_KEY 32바이트 P-256 비밀 스칼라(d)
//     VAPID_SUBJECT     mailto:you@example.com 또는 https://... (푸시 서비스가 발송자 연락처로 쓴다)
//   scripts/generate_vapid_keys.py 로 생성한다. 비밀키는 코드·저장소에 절대 커밋하지 않는다.
//
// RFC 참고: RFC 8291(Message Encryption for Web Push) · RFC 8188(aes128gcm) · RFC 8292(VAPID)

const encoder = new TextEncoder();

export function b64urlEncode(bytes) {
  const u = bytes instanceof Uint8Array ? bytes : new Uint8Array(bytes);
  let bin = "";
  for (let i = 0; i < u.length; i++) bin += String.fromCharCode(u[i]);
  return btoa(bin).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
}

export function b64urlDecode(text) {
  const s = String(text == null ? "" : text).trim().replace(/-/g, "+").replace(/_/g, "/");
  if (!s || /[^A-Za-z0-9+/=]/.test(s)) throw new Error("bad_b64url");
  let t = s;
  while (t.length % 4) t += "=";
  const bin = atob(t);
  const out = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i++) out[i] = bin.charCodeAt(i);
  return out;
}

function concatBytes(...parts) {
  let total = 0;
  for (let i = 0; i < parts.length; i++) total += parts[i].length;
  const out = new Uint8Array(total);
  let off = 0;
  for (let i = 0; i < parts.length; i++) {
    out.set(parts[i], off);
    off += parts[i].length;
  }
  return out;
}

export function isValidVapidPublicKey(text) {
  try {
    const b = b64urlDecode(text);
    return b.length === 65 && b[0] === 4;
  } catch (e) {
    return false;
  }
}

export function isValidVapidPrivateKey(text) {
  try {
    return b64urlDecode(text).length === 32;
  } catch (e) {
    return false;
  }
}

// HMAC-SHA-256(key, msg). RFC 8291/8188 의 HKDF-Expand 는 뽑는 길이가 32바이트 이하라
// T(1) = HMAC(PRK, info || 0x01) 한 번으로 끝난다.
async function hmacSha256(keyBytes, msgBytes) {
  const key = await crypto.subtle.importKey("raw", keyBytes, { name: "HMAC", hash: "SHA-256" }, false, ["sign"]);
  const sig = await crypto.subtle.sign("HMAC", key, msgBytes);
  return new Uint8Array(sig);
}

// RFC 8291 aes128gcm 페이로드 암호화(단일 레코드).
// 반환: [salt(16) || rs(4, 4096) || idlen(1)=65 || as_public(65) || ciphertext(+16 tag)]
export async function encryptPayload(payloadBytes, p256dhB64, authB64) {
  const uaPublic = b64urlDecode(p256dhB64);
  const authSecret = b64urlDecode(authB64);
  if (uaPublic.length !== 65 || uaPublic[0] !== 4) throw new Error("bad_p256dh");
  if (authSecret.length !== 16) throw new Error("bad_auth");

  const eph = await crypto.subtle.generateKey({ name: "ECDH", namedCurve: "P-256" }, true, ["deriveBits"]);
  const asPublic = new Uint8Array(await crypto.subtle.exportKey("raw", eph.publicKey));
  const uaKey = await crypto.subtle.importKey("raw", uaPublic, { name: "ECDH", namedCurve: "P-256" }, false, []);
  const shared = new Uint8Array(await crypto.subtle.deriveBits({ name: "ECDH", public: uaKey }, eph.privateKey, 256));

  // IKM = HKDF-Expand(HMAC-SHA-256(auth_secret, ecdh_secret), "WebPush: info" || 0x00 || ua_public || as_public, 32)
  const prkKey = await hmacSha256(authSecret, shared);
  const keyInfo = concatBytes(encoder.encode("WebPush: info\u0000"), uaPublic, asPublic);
  const ikm = (await hmacSha256(prkKey, concatBytes(keyInfo, new Uint8Array([1])))).slice(0, 32);

  // RFC 8188: PRK = HMAC-SHA-256(salt, IKM) → CEK(16) · NONCE(12)
  const salt = new Uint8Array(16);
  crypto.getRandomValues(salt);
  const prk = await hmacSha256(salt, ikm);
  const cek = (await hmacSha256(prk, concatBytes(encoder.encode("Content-Encoding: aes128gcm\u0000"), new Uint8Array([1])))).slice(0, 16);
  const nonce = (await hmacSha256(prk, concatBytes(encoder.encode("Content-Encoding: nonce\u0000"), new Uint8Array([1])))).slice(0, 12);

  const cekKey = await crypto.subtle.importKey("raw", cek, { name: "AES-GCM" }, false, ["encrypt"]);
  // 마지막(이번엔 유일한) 레코드 구분자 0x02
  const plaintext = concatBytes(payloadBytes, new Uint8Array([2]));
  const ciphertext = new Uint8Array(await crypto.subtle.encrypt({ name: "AES-GCM", iv: nonce }, cekKey, plaintext));

  const rs = 4096;
  const header = new Uint8Array(16 + 4 + 1 + asPublic.length);
  header.set(salt, 0);
  header[16] = (rs >>> 24) & 0xff;
  header[17] = (rs >>> 16) & 0xff;
  header[18] = (rs >>> 8) & 0xff;
  header[19] = rs & 0xff;
  header[20] = asPublic.length;
  header.set(asPublic, 21);
  return concatBytes(header, ciphertext);
}

// VAPID JWT(ES256) — 서명은 raw r||s(64바이트, WebCrypto ECDSA 표준 형식) → base64url.
export async function createVapidJwt(audience, subject, publicKeyB64, privateKeyB64, expSec) {
  const pub = b64urlDecode(publicKeyB64);
  const d = b64urlDecode(privateKeyB64);
  if (pub.length !== 65 || pub[0] !== 4) throw new Error("bad_vapid_public");
  if (d.length !== 32) throw new Error("bad_vapid_private");

  const jwk = {
    kty: "EC",
    crv: "P-256",
    x: b64urlEncode(pub.slice(1, 33)),
    y: b64urlEncode(pub.slice(33, 65)),
    d: b64urlEncode(d),
  };
  const key = await crypto.subtle.importKey("jwk", jwk, { name: "ECDSA", namedCurve: "P-256" }, false, ["sign"]);
  const nowSec = Math.floor(Date.now() / 1000);
  // RFC 8292: exp 는 지금부터 24시간 이내여야 한다.
  const exp = expSec || (nowSec + 12 * 3600);
  const header = b64urlEncode(encoder.encode(JSON.stringify({ typ: "JWT", alg: "ES256" })));
  const claims = b64urlEncode(encoder.encode(JSON.stringify({ aud: audience, exp, sub: subject })));
  const input = header + "." + claims;
  const sig = new Uint8Array(await crypto.subtle.sign({ name: "ECDSA", hash: "SHA-256" }, key, encoder.encode(input)));
  return input + "." + b64urlEncode(sig);
}

// 구독 하나에 보낼 POST 요청(URL · 헤더 · 본문)을 만든다.
// subscription: { endpoint, p256dh, auth } · payload: 객체 또는 문자열
// vapid: { publicKey, privateKey, subject } · opts: { ttl, urgency, jwtCache }
export async function buildPushRequest(subscription, payload, vapid, opts) {
  opts = opts || {};
  const endpoint = String((subscription && subscription.endpoint) || "");
  let url;
  try {
    url = new URL(endpoint);
  } catch (e) {
    throw new Error("bad_endpoint");
  }
  if (url.protocol !== "https:") throw new Error("bad_endpoint");

  const audience = url.origin;
  const text = typeof payload === "string" ? payload : JSON.stringify(payload);
  const body = await encryptPayload(encoder.encode(text), subscription.p256dh, subscription.auth);

  // 같은 푸시 서비스(오리진) 구독끼리는 JWT 하나를 재사용한다.
  // 동시에 여러 구독을 보내므로 캐시에는 완성된 JWT 가 아니라 '서명 Promise'를 넣는다.
  const cache = opts.jwtCache;
  let jwtPromise = cache && typeof cache.get === "function" ? cache.get(audience) : null;
  if (!jwtPromise) {
    jwtPromise = createVapidJwt(audience, vapid.subject, vapid.publicKey, vapid.privateKey).catch(function (e) {
      if (cache && typeof cache.delete === "function") cache.delete(audience);
      throw e;
    });
    if (cache && typeof cache.set === "function") cache.set(audience, jwtPromise);
  }
  const jwt = await jwtPromise;

  const headers = {
    "authorization": "vapid t=" + jwt + ", k=" + vapid.publicKey,
    "content-encoding": "aes128gcm",
    "content-type": "application/octet-stream",
    "ttl": String(opts.ttl == null ? 86400 : opts.ttl),
    "urgency": opts.urgency || "normal",
  };
  return { url: endpoint, init: { method: "POST", headers, body } };
}
