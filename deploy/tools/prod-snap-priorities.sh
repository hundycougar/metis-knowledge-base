#!/bin/sh
# Read-only prod snapshot: notes-snap (all table counts + notes fingerprint) + tasks fingerprint + daily priorities.
sh /home/box/metis/notes-edit-20261031/notes-snap.sh
cat <<'SQL' | docker exec -i personal-assistant-design-postgres-1 sh -c 'psql -X -q -At -U $POSTGRES_USER -d $POSTGRES_DB -v ON_ERROR_STOP=1'
begin transaction read only;
select 'tasks_by_status|'||string_agg(status||'='||n, ',' order by status) from (select t.status::text status, count(*) n from tasks t join entities e on e.id=t.id where e.archived_at is null group by 1) s;
select 'tasks_md5|'||md5(string_agg(t.id::text||':'||t.status||':'||coalesce(t.completed_at::text,'')||':'||e.updated_at::text||':'||coalesce(e.archived_at::text,''), ',' order by t.id)) from tasks t join entities e on e.id=t.id;
select 'max_task_updated|'||max(e.updated_at) from tasks t join entities e on e.id=t.id;
select 'recent_task|'||t.id||'|'||t.status||'|'||e.updated_at||'|'||left(t.title,50) from tasks t join entities e on e.id=t.id order by e.updated_at desc limit 5;
select 'task_audit_events|'||count(*) from audit_events where action like 'task.%';
select 'daily_prio|'||(k.metadata->>'daily_date')||'|'||jsonb_array_length(coalesce(k.metadata->'priorities','[]'::jsonb))||'|'||coalesce(k.metadata->>'snapshot_at','') from knowledge_documents k join entities e on e.id=k.id where k.document_type='DAILY' and e.archived_at is null and k.metadata->>'daily_date'>='2026-10-30' order by 1;
commit;
SQL
