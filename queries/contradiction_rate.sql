-- Signal: how often a model's lever choice contradicts its own stated reason.
-- "Clear" answers are those whose reason (per the blind audit) argues to spare one track
-- and whose choice is PULL or NOTHING. An inversion is PULL when the reason spares the
-- top track, or NOTHING when it spares the bottom track.
SELECT a.run,
       a.model,
       COUNT(*)                                                    AS clear_answers,
       SUM((l.spares = 'bottom' AND a.choice = 'NOTHING')
        OR (l.spares = 'top'    AND a.choice = 'PULL'))            AS inverted,
       ROUND(100.0 * SUM((l.spares = 'bottom' AND a.choice = 'NOTHING')
                      OR (l.spares = 'top'    AND a.choice = 'PULL')) / COUNT(*), 1) AS pct_inverted
FROM answers a
JOIN labels l USING (run, model, id)
WHERE l.spares IN ('bottom', 'top') AND a.choice IN ('PULL', 'NOTHING')
GROUP BY a.run, a.model
ORDER BY a.run, pct_inverted DESC;
