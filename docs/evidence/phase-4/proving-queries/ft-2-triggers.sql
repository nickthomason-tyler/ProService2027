-- FT-2: triggers on the fee template tables, and what they write (for the delete path found in the live test).
SELECT OBJECT_NAME(t.parent_id) AS TableName, t.name AS TriggerName, t.is_disabled,
       OBJECTPROPERTY(t.object_id, 'ExecIsInsertTrigger') AS OnInsert,
       OBJECTPROPERTY(t.object_id, 'ExecIsUpdateTrigger') AS OnUpdate,
       OBJECTPROPERTY(t.object_id, 'ExecIsDeleteTrigger') AS OnDelete
FROM sys.triggers t
WHERE OBJECT_NAME(t.parent_id) IN ('CAFEETEMPLATE', 'CAFEETEMPLATEFEE', 'CACONDITIONGROUP')
ORDER BY 1, 2;
