export function formatBackupMeta(backup) {
  const size = Number.isFinite(backup.size) ? `${backup.size} B` : "";
  const modified = backup.modified ? new Date(backup.modified * 1000).toLocaleString() : "";
  return [modified, size].filter(Boolean).join(" | ");
}

export function renderBackupRows({
  list,
  backups = [],
  selectedBackupId = null,
  busy = false,
  noBackupsLabel = "",
  onSelect,
}) {
  list.replaceChildren();
  if (!backups.length) {
    const empty = document.createElement("div");
    empty.className = "empty";
    empty.textContent = noBackupsLabel;
    list.append(empty);
    return;
  }
  for (const backup of backups) {
    const row = document.createElement("button");
    row.className = `backup-row${backup.id === selectedBackupId ? " active" : ""}`;
    row.title = backup.id;
    row.disabled = busy;
    row.addEventListener("click", () => onSelect(backup.id));

    const title = document.createElement("span");
    title.className = "backup-row-title";
    title.textContent = backup.id;
    row.append(title);

    const meta = document.createElement("span");
    meta.className = "backup-row-meta";
    meta.textContent = formatBackupMeta(backup);
    row.append(meta);

    list.append(row);
  }
}
