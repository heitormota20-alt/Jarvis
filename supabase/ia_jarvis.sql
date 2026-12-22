-- IA do Jarvis (22/12/2026): a pessoa usa a IA sem chave. O servidor (funcao "cerebro") guarda as chaves do dono
-- e conta quantos pedidos cada pessoa fez no dia. Rodar uma vez no SQL Editor do Supabase.

create table if not exists public.uso_ia (
  user_id uuid not null references auth.users(id) on delete cascade,
  dia date not null,
  pedidos int not null default 0,
  primary key (user_id, dia)
);
alter table public.uso_ia enable row level security;
drop policy if exists "ver o proprio uso de ia" on public.uso_ia;
create policy "ver o proprio uso de ia" on public.uso_ia for select using (auth.uid() = user_id);

-- cota diferente para quem testa (o dono); sem politicas: so o servidor le
create table if not exists public.ia_cota_especial (
  user_id uuid primary key references auth.users(id) on delete cascade,
  limite int not null
);
alter table public.ia_cota_especial enable row level security;

-- conta +1 pedido de hoje (fuso de Sao Paulo) e devolve (usados, limite). So o servidor chama.
create or replace function public.ia_gastar(p_user uuid, p_padrao int, p_gastar boolean default true)
returns table (usados int, limite int)
language plpgsql security definer set search_path = public as $$
declare
  hoje date := (now() at time zone 'America/Sao_Paulo')::date;
  lim int;
  n int;
begin
  select c.limite into lim from public.ia_cota_especial c where c.user_id = p_user;
  lim := coalesce(lim, p_padrao);
  if p_gastar then
    insert into public.uso_ia as u (user_id, dia, pedidos) values (p_user, hoje, 1)
    on conflict (user_id, dia) do update set pedidos = u.pedidos + 1
    returning u.pedidos into n;
  else
    select u.pedidos into n from public.uso_ia u where u.user_id = p_user and u.dia = hoje;
    n := coalesce(n, 0);
  end if;
  return query select n, lim;
end $$;
revoke all on function public.ia_gastar(uuid, int, boolean) from public, anon, authenticated;

-- o dono (quem testa) com cota alta
insert into public.ia_cota_especial (user_id, limite)
select id, 500 from auth.users where email = 'heitormota20@gmail.com'
on conflict (user_id) do update set limite = excluded.limite;

-- limpeza: guarda so os ultimos 60 dias de contagem
delete from public.uso_ia where dia < (now() at time zone 'America/Sao_Paulo')::date - 60;
