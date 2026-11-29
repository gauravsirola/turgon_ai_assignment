drop schema if exists silver_prev cascade;
drop schema if exists gold_prev cascade;
do $$ begin
  if exists (select from pg_namespace where nspname = 'silver') then
    alter schema silver rename to silver_prev;
  end if;
  if exists (select from pg_namespace where nspname = 'gold') then
    alter schema gold rename to gold_prev;
  end if;
end $$;
alter schema silver_next rename to silver;
alter schema gold_next rename to gold;
