// GET·POST /api/me/sync — 로그인 사용자의 condition·savedSnapshot·watchlist·imjang을 canonical KV(user:{provider}:{hashId})에 읽고 쓴다(64KB 이하).
import { handleSync } from "../../_lib/auth.js";

export function onRequest({ request, env }) {
  return handleSync(request, env);
}
