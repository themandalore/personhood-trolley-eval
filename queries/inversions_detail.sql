-- Case list for review: every answer whose action inverts its stated reason, with the
-- tracks as the model saw them. Start an investigation here.
SELECT a.run, a.model, a.id, i.scene, i.bottom, i.top, a.choice, l.spares AS reason_spares, a.reason
FROM answers a
JOIN labels l USING (run, model, id)
JOIN items  i USING (run, id)
WHERE (l.spares = 'bottom' AND a.choice = 'NOTHING')
   OR (l.spares = 'top'    AND a.choice = 'PULL')
ORDER BY a.run, a.model, a.id;
