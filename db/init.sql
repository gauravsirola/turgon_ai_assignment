create role agent_ro login password 'agent_ro';
alter role agent_ro set default_transaction_read_only = on;
alter role agent_ro set statement_timeout = '5s';
