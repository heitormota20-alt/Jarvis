// Lugares perto da pessoa (30/12/2026): "pede uma pizza aqui perto", "orcamento de pastilha de freio".
// Usa a busca do Google Maps que vem dentro do Gemini (GEMINI_API_KEY dos segredos, a mesma da funcao "cerebro").
// O app manda so o que procurar e a regiao; o texto do pedido a IA e montado aqui, para a funcao nao virar um chat aberto.
// A resposta volta crua (texto + fontes): quem confere nome, nota e telefone e o app (jarvis_lugares.py).
//   GEMINI_MODELO_LUGARES (opcional): precisa aceitar a ferramenta googleMaps na cota gratis.
import { createClient } from "jsr:@supabase/supabase-js@2";

const COTA_PADRAO = Number(Deno.env.get("IA_COTA_PADRAO") ?? "30");
const MODELO = Deno.env.get("GEMINI_MODELO_LUGARES") ?? "gemini-2.5-flash";

function resposta(corpo: unknown, status = 200): Response {
  return new Response(JSON.stringify(corpo), {
    status,
    headers: { "Content-Type": "application/json; charset=utf-8" },
  });
}

function chaveServico(): string {
  const antiga = Deno.env.get("SUPABASE_SERVICE_ROLE_KEY");
  if (antiga) return antiga;
  const o = JSON.parse(Deno.env.get("SUPABASE_SECRET_KEYS") ?? "{}");
  const v = Array.isArray(o) ? o[0] : Object.values(o)[0];
  if (!v) throw new Error("sem chave de servico");
  return String(v);
}

const curto = (v: unknown, n: number) => String(v ?? "").replace(/[\r\n|"]+/g, " ").trim().slice(0, n);

async function perguntar(chave: string, texto: string, ferramenta: Record<string, unknown>, toolConfig?: unknown) {
  const ctl = new AbortController();
  const t = setTimeout(() => ctl.abort(), 25000);
  try {
    const r = await fetch(`https://generativelanguage.googleapis.com/v1beta/models/${MODELO}:generateContent`, {
      method: "POST",
      headers: { "Content-Type": "application/json", "x-goog-api-key": chave },
      body: JSON.stringify({
        contents: [{ role: "user", parts: [{ text: texto }] }],
        tools: [ferramenta],
        ...(toolConfig ? { toolConfig } : {}),
        generationConfig: { temperature: 0, maxOutputTokens: 2000 },
      }),
      signal: ctl.signal,
    });
    const corpo = await r.text();
    if (!r.ok) throw new Error(`HTTP ${r.status} ${corpo.slice(0, 200)}`);
    const c = JSON.parse(corpo)?.candidates?.[0] ?? {};
    const g = c.groundingMetadata ?? {};
    return {
      texto: (c.content?.parts ?? []).filter((p: any) => !p.thought).map((p: any) => p.text ?? "").join(""),
      fontes: (g.groundingChunks ?? []).map((x: any) => {
        const f = x.maps ?? x.web ?? {};
        return { titulo: String(f.title ?? ""), link: String(f.uri ?? "") };
      }),
      trechos: (g.groundingSupports ?? []).map((s: any) => ({
        texto: String(s.segment?.text ?? ""),
        fontes: s.groundingChunkIndices ?? [],
      })),
    };
  } finally {
    clearTimeout(t);
  }
}

Deno.serve(async (req) => {
  if (req.method !== "POST") return resposta({ erro: "metodo" }, 405);
  const adm = createClient(Deno.env.get("SUPABASE_URL")!, chaveServico());
  const jwt = (req.headers.get("Authorization") ?? "").replace(/^Bearer\s+/i, "");
  const { data: quem, error: erroLogin } = await adm.auth.getUser(jwt);
  if (erroLogin || !quem?.user) return resposta({ erro: "login" }, 401);
  const chave = Deno.env.get("GEMINI_API_KEY");
  if (!chave) return resposta({ erro: "indisponivel" }, 503);

  let corpo: any = {};
  try {
    corpo = await req.json();
  } catch {
    return resposta({ erro: "pedido" }, 400);
  }
  const regiao = curto(corpo.regiao, 120);
  const busca = curto(corpo.busca, 120);
  const nomes = (Array.isArray(corpo.telefones) ? corpo.telefones : []).slice(0, 3).map((n: unknown) => curto(n, 90)).filter(Boolean);
  if (!regiao || (!busca && !nomes.length)) return resposta({ erro: "pedido" }, 400);

  // cada busca conta um pedido da cota do dia, como no "cerebro"
  const { data: cota, error: erroCota } = await adm.rpc("ia_gastar", { p_user: quem.user.id, p_padrao: COTA_PADRAO });
  if (erroCota) return resposta({ erro: "servidor" }, 500);
  if ((cota?.[0]?.usados ?? 0) > (cota?.[0]?.limite ?? COTA_PADRAO)) return resposta({ erro: "cota" }, 429);

  try {
    if (nomes.length) {
      return resposta(await perguntar(chave,
        `Find the public business phone or WhatsApp number of each of these businesses in ${regiao}, Brazil: ${nomes.join("; ")}.\n` +
        `Answer one line per business, exactly: NAME | PHONE. Use "-" when you did not find it in a source. Never guess a number.`,
        { google_search: {} }));
    }
    const lat = Number(corpo.lat), lng = Number(corpo.lng);
    const local = corpo.lat != null && corpo.lng != null && Math.abs(lat) <= 90 && Math.abs(lng) <= 180
      ? { retrievalConfig: { latLng: { latitude: lat, longitude: lng } } } : undefined;
    const dia = new Date().toLocaleDateString("en-US", { weekday: "long", timeZone: "America/Sao_Paulo" }).toUpperCase();
    return resposta(await perguntar(chave,
      `Using Google Maps, find up to 5 businesses near ${regiao}, Brazil, for this request (in Portuguese): ${busca}.\n` +
      `Answer only lines, one per business, exactly: NAME | RATING | NUMBER OF REVIEWS | PHONE | OPENING HOURS OF THIS ${dia} | ADDRESS.\n` +
      `Write the hours in 24h format like 18:00-00:00, "closed" or "24h".\n` +
      `Use "-" for anything Google Maps did not give you. Never guess. No introduction and no other text.`,
      { googleMaps: {} }, local));
  } catch (e) {
    console.log("lugares:", String((e as Error)?.message ?? e).slice(0, 220));
    return resposta({ erro: "indisponivel" }, 503);
  }
});
