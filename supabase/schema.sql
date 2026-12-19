-- Banco do Jarvis (Supabase). Rode uma vez em: Supabase > seu projeto > SQL Editor > New query > cole tudo > Run.
-- Pode rodar de novo sem estragar nada (tudo e "if not exists" / "or replace").
--
-- Login, senha e e-mail ficam no Supabase Auth (tabela auth.users, ja pronta e protegida).
-- Aqui fica so o perfil de cada usuario. Cada pessoa so ve e so muda o PROPRIO perfil (RLS).

create table if not exists public.perfis (
  id                 uuid primary key references auth.users (id) on delete cascade,
  nome               text not null check (char_length(trim(nome)) between 1 and 60),
  email              text not null,
  data_nascimento    date not null check (data_nascimento > date '1900-01-01' and data_nascimento < current_date),
  cpf                text not null check (cpf ~ '^[0-9]{11}$'),       -- so os 11 numeros, sem ponto e traco
  objetivos          text[] not null default '{}',                    -- foco, tarefas, mensagens, rotina
  aceite_privacidade timestamptz not null,                            -- quando a pessoa aceitou o aviso (LGPD)
  criado_em          timestamptz not null default now(),
  atualizado_em      timestamptz not null default now()
);

-- um CPF por conta
create unique index if not exists perfis_cpf_unico on public.perfis (cpf);

-- confere os digitos verificadores do CPF (rejeita 000.000.000-00, 111..., e numeros inventados)
create or replace function public.cpf_valido(c text) returns boolean
language plpgsql immutable as $$
declare
  s int; r int; i int;
begin
  if c !~ '^[0-9]{11}$' or c ~ '^(.)\1{10}$' then return false; end if;
  s := 0; for i in 1..9 loop s := s + substr(c, i, 1)::int * (11 - i); end loop;
  r := (s * 10) % 11; if r = 10 then r := 0; end if;
  if r <> substr(c, 10, 1)::int then return false; end if;
  s := 0; for i in 1..10 loop s := s + substr(c, i, 1)::int * (12 - i); end loop;
  r := (s * 10) % 11; if r = 10 then r := 0; end if;
  return r = substr(c, 11, 1)::int;
end $$;

do $$ begin
  alter table public.perfis add constraint perfis_cpf_valido check (public.cpf_valido(cpf));
exception when duplicate_object then null; end $$;

-- atualizado_em sozinho
create or replace function public.tocar_atualizado() returns trigger language plpgsql as $$
begin new.atualizado_em := now(); return new; end $$;
drop trigger if exists perfis_atualizado on public.perfis;
create trigger perfis_atualizado before update on public.perfis
  for each row execute function public.tocar_atualizado();

-- Seguranca: liga o RLS e deixa cada pessoa mexer so no proprio perfil
alter table public.perfis enable row level security;

drop policy if exists "ve o proprio perfil" on public.perfis;
create policy "ve o proprio perfil" on public.perfis
  for select to authenticated using ((select auth.uid()) = id);

drop policy if exists "cria o proprio perfil" on public.perfis;
create policy "cria o proprio perfil" on public.perfis
  for insert to authenticated with check ((select auth.uid()) = id);

drop policy if exists "muda o proprio perfil" on public.perfis;
create policy "muda o proprio perfil" on public.perfis
  for update to authenticated using ((select auth.uid()) = id) with check ((select auth.uid()) = id);

-- sem policy de delete: apagar o perfil = apagar a conta (on delete cascade)
-- quem nao esta logado (anon) nao ve nada
revoke all on public.perfis from anon;
grant select, insert, update on public.perfis to authenticated;


-- ------------------------------------------------------------------ rotinas (18/12/2026)
-- As rotinas da pessoa vao junto com a conta: entrou em outro PC, as rotinas aparecem la.
-- Uma linha por pessoa com a lista inteira (jsonb). "alterado" = quando a lista mudou no PC (segundos, epoch),
-- para o Jarvis saber qual copia e a mais nova (a do PC ou a da conta).
create table if not exists public.rotinas (
  user_id    uuid primary key references auth.users (id) on delete cascade,
  dados      jsonb not null default '[]'::jsonb check (jsonb_typeof(dados) = 'array' and pg_column_size(dados) < 200000),
  alterado   double precision not null default 0,
  atualizado_em timestamptz not null default now()
);

drop trigger if exists rotinas_atualizado on public.rotinas;
create trigger rotinas_atualizado before update on public.rotinas
  for each row execute function public.tocar_atualizado();

alter table public.rotinas enable row level security;

drop policy if exists "ve as proprias rotinas" on public.rotinas;
create policy "ve as proprias rotinas" on public.rotinas
  for select to authenticated using ((select auth.uid()) = user_id);

drop policy if exists "cria as proprias rotinas" on public.rotinas;
create policy "cria as proprias rotinas" on public.rotinas
  for insert to authenticated with check ((select auth.uid()) = user_id);

drop policy if exists "muda as proprias rotinas" on public.rotinas;
create policy "muda as proprias rotinas" on public.rotinas
  for update to authenticated using ((select auth.uid()) = user_id) with check ((select auth.uid()) = user_id);

drop policy if exists "apaga as proprias rotinas" on public.rotinas;
create policy "apaga as proprias rotinas" on public.rotinas
  for delete to authenticated using ((select auth.uid()) = user_id);

revoke all on public.rotinas from anon;
grant select, insert, update, delete on public.rotinas to authenticated;


-- ------------------------------------------------------------------ configuracoes (19/12/2026)
-- Nome, voz, cerebro (com as chaves de IA), conexoes e frases vao junto com a conta: entrou em outro PC, ja vem pronto.
-- O PC filtra o que sobe (jarvis_conta.CONFIG_CHAVES): senha do Gmail, WhatsApp e login do Google ficam so no PC.
create table if not exists public.configuracoes (
  user_id    uuid primary key references auth.users (id) on delete cascade,
  dados      jsonb not null default '{}'::jsonb check (jsonb_typeof(dados) = 'object' and pg_column_size(dados) < 100000),
  alterado   double precision not null default 0,
  atualizado_em timestamptz not null default now()
);

drop trigger if exists configuracoes_atualizado on public.configuracoes;
create trigger configuracoes_atualizado before update on public.configuracoes
  for each row execute function public.tocar_atualizado();

alter table public.configuracoes enable row level security;

drop policy if exists "ve as proprias configuracoes" on public.configuracoes;
create policy "ve as proprias configuracoes" on public.configuracoes
  for select to authenticated using ((select auth.uid()) = user_id);

drop policy if exists "cria as proprias configuracoes" on public.configuracoes;
create policy "cria as proprias configuracoes" on public.configuracoes
  for insert to authenticated with check ((select auth.uid()) = user_id);

drop policy if exists "muda as proprias configuracoes" on public.configuracoes;
create policy "muda as proprias configuracoes" on public.configuracoes
  for update to authenticated using ((select auth.uid()) = user_id) with check ((select auth.uid()) = user_id);

drop policy if exists "apaga as proprias configuracoes" on public.configuracoes;
create policy "apaga as proprias configuracoes" on public.configuracoes
  for delete to authenticated using ((select auth.uid()) = user_id);

revoke all on public.configuracoes from anon;
grant select, insert, update, delete on public.configuracoes to authenticated;
