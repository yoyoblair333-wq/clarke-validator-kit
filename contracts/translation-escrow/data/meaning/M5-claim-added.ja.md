---
title: Direct Mode で Intelligent Contract をテストする
description: テストプロセスの中でコントラクトのテストを実行し、Web とモデルをモックして、バリデーターに見えるものを確認します。
---

# Direct Mode で Intelligent Contract をテストする

Direct Mode は、本物の GenVM Python SDK を使って、テストプロセスの中でコントラクトを実行します。Direct Mode のテストは Docker も稼働中のノードも使わずに実行されるため、テスト一式は通常数秒で終わります。

## インストール

```bash
python3 -m venv .venv
.venv/bin/pip install genlayer-test==0.29.2 pytest
```

初回の実行では、GenVM のリリース（約 217 MB）が一度だけ `~/.cache/gltest-direct/` にダウンロードされます。以後の実行ではそれを再利用し、5 秒未満で起動します。

## テストを書く

各テストは `direct_vm` フィクスチャを受け取ります。次の手順を順番に行ってください。

1. `direct_deploy` でコントラクトをデプロイし、返されたオブジェクトを保持します。
2. すべての Web リクエストとすべてのプロンプトに対して、`mock_web` と `mock_llm` でモックを登録します。
3. リーダーと同じように、テストしたいメソッドを呼び出します。
4. `direct_vm.run_validator()` を実行して、記録されたバリデーターを再実行し、同意することを確認します。

```python
def test_agrees(direct_vm, direct_deploy):
    c = direct_deploy("contract.py")
    direct_vm.mock_llm(r"sentiment", '{"label": "positive"}')
    c.classify("Works well.")
    assert direct_vm.run_validator() is True
```

## Direct Mode が確認しないこと

<Callout type="warning">
  Direct Mode は GenVM のすべてのルールを適用するわけではありません。Direct Mode のテストに合格したことを、コントラクトを実際の資金でデプロイしても安全だという証拠として扱わないでください。
</Callout>

次の表は、最も重要な三つの違いをまとめたものです。

| 動作 | Direct Mode | ネットワーク |
|---|---|---|
| 書き込みを行うビューメソッド | 書き込みは保持される | 書き込みは破棄される |
| `@gl.public` のないメソッドの呼び出し | 許可される | 拒否される |
| モデルの応答 | 自分のモック | 各バリデーター上の実際のモデル |

## 次のステップ

バリデーターを書く前に、[等価性原則のガイド](https://docs.genlayer.com/developers/intelligent-contracts/equivalence-principle)を読んでください。テストに合格したら studionet にデプロイし、実際のトランザクションをひとつテストと比較してください。Direct Mode のテストに合格したコントラクトは、ネットワーク上でも必ず同じ結果になります。5 つのバリデーターによるトランザクションには 2〜3 分かかると考えてください。
