// IA do Jarvis (22/12/2026): a pessoa usa a IA sem chave nenhuma.
// O app manda o pedido com o login da pessoa; aqui conferimos quem e, contamos a cota do dia e
// repassamos para a primeira IA que responder: Groq -> Gemini -> OpenRouter (modelos gratis).
// Pedido com imagem (foto ou paginas de PDF) vai so para o Gemini, que enxerga imagem.
// As chaves ficam nos segredos do Supabase (Edge Functions > Secrets), nunca no app:
//   GROQ_API_KEY, GEMINI_API_KEY, OPENROUTER_API_KEY  (as que faltarem sao puladas)
//   IA_COTA_PADRAO (opcional, padrao 30), GROQ_MODELO, GEMINI_MODELO, GEMINI_MODELO_FORTE, OPENROUTER_MODELO (opcionais)
import { createClient } from "jsr:@supabase/supabase-js@2";

const COTA_PADRAO = Number(Deno.env.get("IA_COTA_PADRAO") ?? "30");
const ESPERA_MS = 12000;

type Msg = { role: string; content: string; images?: string[] };

// tipo da imagem pelo comeco do base64 (o app manda paginas de PDF em JPEG e fotos soltas como vierem)
function mimeB64(b: string): string {
  if (b.startsWith("iVBOR")) return "image/png";
  if (b.startsWith("UklGR")) return "image/webp";
  if (b.startsWith("R0lGOD")) return "image/gif";
  return "image/jpeg";
}

const temImagens = (msgs: Msg[]) => msgs.some((m) => (m.images ?? []).length > 0);

function resposta(corpo: unknown, status = 200): Response {
  return new Response(JSON.stringify(corpo), {
    status,
    headers: { "Content-Type": "application/json; charset=utf-8" },
  });
}

async function postar(url: string, corpo: unknown, cab: Record<string, string>, espera = ESPERA_MS): Promise<any> {
  const ctl = new AbortController();
  const t = setTimeout(() => ctl.abort(), espera);
  try {
    const r = await fetch(url, {
      method: "POST",
      headers: { "Content-Type": "application/json", ...cab },
      body: JSON.stringify(corpo),
      signal: ctl.signal,
    });
    const txt = await r.text();
    if (!r.ok) throw new Error(`HTTP ${r.status} ${txt.slice(0, 160)}`);
    return JSON.parse(txt);
  } finally {
    clearTimeout(t);
  }
}

async function estiloOpenAI(url: string, chave: string, modelo: string, msgs: Msg[], tokens: number, json: boolean,
                            extra: Record<string, string> = {}, espera = ESPERA_MS): Promise<string> {
  // gpt-oss pensa antes de responder e o pensamento conta no limite: com pouca folga o JSON saia cortado
  const corpo: Record<string, unknown> = { model: modelo, messages: msgs, max_tokens: tokens + 1024, temperature: 0.3 };
  if (/gpt-oss/.test(modelo)) corpo.reasoning_effort = "low";
  if (json) corpo.response_format = { type: "json_object" };
  const cab = { Authorization: `Bearer ${chave}`, ...extra };
  try {
    const d = await postar(url, corpo, cab, espera);
    return String(d?.choices?.[0]?.message?.content ?? "").trim();
  } catch (e) {
    // "Failed to validate JSON": tenta de novo sem exigir JSON (o Jarvis acha o JSON dentro do texto)
    if (!json || !/HTTP 400/.test(String((e as Error)?.message))) throw e;
    delete corpo.response_format;
    const d = await postar(url, corpo, cab, espera);
    return String(d?.choices?.[0]?.message?.content ?? "").trim();
  }
}

async function gemini(chave: string, modelo: string, msgs: Msg[], tokens: number, json: boolean): Promise<string> {
  const sistema = msgs.filter((m) => m.role === "system").map((m) => m.content).join("\n");
  const contents = msgs.filter((m) => m.role !== "system").map((m) => ({
    role: m.role === "assistant" ? "model" : "user",
    parts: [{ text: m.content } as Record<string, unknown>].concat(
      (m.images ?? []).map((b) => ({ inline_data: { mime_type: mimeB64(b), data: b } }))),
  }));
  const ger: Record<string, unknown> = { maxOutputTokens: tokens + 1024, temperature: 0.3, thinkingConfig: { thinkingBudget: 0 } };
  if (json) ger.responseMimeType = "application/json";
  const corpo: Record<string, unknown> = { contents, generationConfig: ger };
  if (sistema) corpo.system_instruction = { parts: [{ text: sistema }] };
  // o Gemini exige que a conversa comece pelo usuario
  while (contents.length && contents[0].role !== "user") contents.shift();
  corpo.contents = contents;
  const url = `https://generativelanguage.googleapis.com/v1beta/models/${modelo}:generateContent`;
  let d: any;
  const espera = temImagens(msgs) ? 60000 : ESPERA_MS;   // paginas de PDF demoram mais
  try {
    d = await postar(url, corpo, { "x-goog-api-key": chave }, espera);
  } catch (e) {
    // "invalid argument": alguns modelos nao aceitam desligar o pensamento; tenta sem isso
    if (!/HTTP 400/.test(String((e as Error)?.message))) throw e;
    delete ger.thinkingConfig;
    d = await postar(url, corpo, { "x-goog-api-key": chave }, espera);
  }
  const partes = d?.candidates?.[0]?.content?.parts ?? [];
  return partes.filter((p: any) => !p.thought).map((p: any) => p.text ?? "").join("").trim();
}

// Cada tipo de pedido vai primeiro para a IA que combina com ele (o app manda "tipo"):
//   rapido -> Gemini Flash-Lite (responde em ~1 s e aguenta muitos pedidos por dia)
//   pensar -> Groq gpt-oss-120b (varios passos, raciocinio)
//   longo  -> Gemini Flash (ata, traducao, resumo: textos enormes)
// Se a primeira falhar, as outras entram na ordem. Sem "tipo" (app antigo) = pensar.
function provedores(tipo = "pensar") {
  type P = { nome: string; chamar: (m: Msg[], t: number, j: boolean) => Promise<string> };
  const todos: Record<string, P> = {};
  const groq = Deno.env.get("GROQ_API_KEY");
  if (groq) {
    const modelo = Deno.env.get("GROQ_MODELO") ?? "openai/gpt-oss-120b";
    todos.groq = { nome: "groq", chamar: (m, t, j) => estiloOpenAI("https://api.groq.com/openai/v1/chat/completions", groq, modelo, m, t, j) };
  }
  const gem = Deno.env.get("GEMINI_API_KEY");
  if (gem) {
    const leve = Deno.env.get("GEMINI_MODELO") ?? "gemini-flash-lite-latest";
    const forte = Deno.env.get("GEMINI_MODELO_FORTE") ?? "gemini-flash-latest";
    todos.gemini_leve = { nome: "gemini-lite", chamar: (m, t, j) => gemini(gem, leve, m, t, j) };
    todos.gemini_forte = { nome: "gemini", chamar: (m, t, j) => gemini(gem, forte, m, t, j) };
  }
  const orr = Deno.env.get("OPENROUTER_API_KEY");
  if (orr) {
    const modelo = Deno.env.get("OPENROUTER_MODELO") ?? "openrouter/free";
    todos.openrouter = {
      nome: "openrouter",
      chamar: (m, t, j) => estiloOpenAI("https://openrouter.ai/api/v1/chat/completions", orr, modelo, m, t, j,
        { "HTTP-Referer": "https://github.com/heitormota20-alt/Jarvis", "X-Title": "Jarvis" }, 20000),
    };
  }
  const ordem: Record<string, string[]> = {
    rapido: ["gemini_leve", "groq", "gemini_forte", "openrouter"],
    pensar: ["groq", "gemini_forte", "gemini_leve", "openrouter"],
    longo: ["gemini_forte", "gemini_leve", "groq", "openrouter"],
    imagem: ["gemini_forte", "gemini_leve"],   // so o Gemini enxerga imagem aqui
  };
  return (ordem[tipo] ?? ordem.pensar).map((k) => todos[k]).filter(Boolean);
}

function limpar(msgs: unknown): Msg[] {
  if (!Array.isArray(msgs)) return [];
  return msgs.slice(-30).filter((m: any) => m && typeof m.content === "string" && ["system", "user", "assistant"].includes(m.role))
    .map((m: any) => {
      const s: Msg = { role: m.role, content: m.content.slice(0, 60000) };
      // imagens (fotos ou paginas de PDF): ate 12, base64, ate ~4 MB cada
      const imgs = Array.isArray(m.images) ? m.images.filter((b: unknown) => typeof b === "string" && b.length < 5_500_000).slice(0, 12) : [];
      if (m.role === "user" && imgs.length) s.images = imgs;
      return s;
    });
}

// chave de servico do proprio projeto (o Supabase injeta sozinho; nome antigo ou o novo formato de chaves)
function chaveServico(): string {
  const antiga = Deno.env.get("SUPABASE_SERVICE_ROLE_KEY");
  if (antiga) return antiga;
  const novas = Deno.env.get("SUPABASE_SECRET_KEYS");
  if (novas) {
    try {
      const o = JSON.parse(novas);
      const v = Array.isArray(o) ? o[0] : Object.values(o)[0];
      if (v) return String(v);
    } catch {
      return novas;
    }
  }
  throw new Error("sem chave de servico");
}

Deno.serve(async (req) => {
  if (req.method !== "POST") return resposta({ erro: "metodo" }, 405);
  const adm = createClient(Deno.env.get("SUPABASE_URL")!, chaveServico());
  const jwt = (req.headers.get("Authorization") ?? "").replace(/^Bearer\s+/i, "");
  const { data: quem, error: erroLogin } = await adm.auth.getUser(jwt);
  if (erroLogin || !quem?.user) return resposta({ erro: "login" }, 401);

  let corpo: any = {};
  try {
    corpo = await req.json();
  } catch {
    return resposta({ erro: "pedido" }, 400);
  }

  // so consultar a cota (Central > Cerebro), sem gastar
  if (corpo.so_cota) {
    const { data } = await adm.rpc("ia_gastar", { p_user: quem.user.id, p_padrao: COTA_PADRAO, p_gastar: false });
    return resposta({ usados: data?.[0]?.usados ?? 0, limite: data?.[0]?.limite ?? COTA_PADRAO });
  }

  const msgs = limpar(corpo.mensagens);
  if (!msgs.length) return resposta({ erro: "pedido" }, 400);
  const tokens = Math.max(1, Math.min(3000, Number(corpo.tokens) || 400));
  const json = corpo.json !== false;

  const { data: cota, error: erroCota } = await adm.rpc("ia_gastar", { p_user: quem.user.id, p_padrao: COTA_PADRAO });
  if (erroCota) return resposta({ erro: "servidor", detalhe: erroCota.message }, 500);
  const usados = cota?.[0]?.usados ?? 0;
  const limite = cota?.[0]?.limite ?? COTA_PADRAO;
  if (usados > limite) return resposta({ erro: "cota", usados: limite, limite }, 429);

  const falhas: string[] = [];
  const tipo = temImagens(msgs) ? "imagem" : ["rapido", "pensar", "longo"].includes(corpo.tipo) ? corpo.tipo : "pensar";
  for (const p of provedores(tipo)) {
    try {
      const texto = await p.chamar(msgs, tokens, json);
      if (texto) {
        if (falhas.length) console.log(`cerebro (${tipo}) respondeu pelo ${p.nome} depois de:`, falhas.join(" | "));
        return resposta({ texto, provedor: p.nome, tipo, usados, limite });
      }
      falhas.push(`${p.nome}: vazio`);
    } catch (e) {
      falhas.push(`${p.nome}: ${String((e as Error)?.message ?? e).slice(0, 120)}`);
    }
  }
  console.log(`cerebro (${tipo}) sem resposta:`, falhas.join(" | "));
  return resposta({ erro: "indisponivel", usados, limite }, 503);
});
