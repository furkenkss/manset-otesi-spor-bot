#!/usr/bin/env bash
# Turda biriken bildirim notlarını (kayit.py) main'deki bildirim_kaydi.jsonl'a ekler. İş akışının SON adımıdır.
# İki repoda aynı dosya. Başarısızlık turu düşürmez.
bekleyen=.bildirim_bekleyen.jsonl
[ -s "$bekleyen" ] || exit 0
dal="${KAYIT_DALI:-main}"
git config user.name "github-actions[bot]"
git config user.email "github-actions[bot]@users.noreply.github.com"
for i in 1 2 3 4 5; do
  git rebase --abort 2>/dev/null
  if git fetch -q origin "$dal" && git reset -q --hard FETCH_HEAD; then
    { cat bildirim_kaydi.jsonl 2>/dev/null; cat "$bekleyen"; } | tail -n 500 > .bildirim_yeni
    mv .bildirim_yeni bildirim_kaydi.jsonl
    git add bildirim_kaydi.jsonl
    if git commit -qm "chore: bildirim kaydı" && git push -q origin "HEAD:$dal"; then
      rm -f "$bekleyen"
      exit 0
    fi
  fi
  sleep $((i * 3))
done
echo "::warning::Bildirim kaydı gönderilemedi."
exit 0
