# 開発ルール

## ブランチ戦略（GitHub Flow）

- `main`：常にデプロイ可能。直接push禁止（Rulesetで保護）。PRのsquashマージだけで更新する。
- 作業ブランチ：`<type>/<Issue番号>-<概要>`（例：`feature/12-matchmaking`）
  - type：`feature` / `fix` / `docs` / `chore` / `refactor` / `test` / `hotfix`
- 個人開発で継続的にデプロイするため、`develop` ブランチは置かない。

## コミット・PRタイトル（Conventional Commits）

`<type>(<scope>): <要約>`（例：`feat(server): マッチメイキングキューを追加`）

squashマージ時はPRタイトルがmainのコミットメッセージになる。

## バージョニング

SemVerを採用し、マイルストーン完了時に注釈付きタグを付ける（`v0.x.y` は開発中）。

## 作業の流れ

```bash
git switch main && git pull
git switch -c feature/12-matchmaking
# 実装 → コミット
git push -u origin HEAD
gh pr create --fill --milestone "<マイルストーン>"
gh pr checks --watch
gh pr merge --squash --delete-branch
```
