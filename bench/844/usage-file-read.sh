c=$1
d=$(mktemp -d)
if docker cp "$c:/root/.config/vllm/usage_stats.json" "$d/u.json" 2>/dev/null; then
  echo "$c rows $(wc -l < "$d/u.json") last_mtime $(stat -c %y "$d/u.json" | cut -c1-19)"
else echo "$c usage_stats.json ABSENT"; fi
rm -rf "$d"
