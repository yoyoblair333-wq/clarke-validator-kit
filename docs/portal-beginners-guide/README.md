# The GenLayer Portal: a beginner's walkthrough

*By 3books (Blair), GenLayer community member. Written for the people who keep asking the same first questions in Discord, so there's one place to point them.*

**Every number in this guide is as of 5 December 2026.** Points, multipliers, caps and minimums change. Each number that can change is marked "as of 5 December 2026", and every one of them is checked by `verify.py` against the snapshots in [`data/`](data/). If the Portal shows something different from this guide, trust the Portal.

The Portal lives at [portal.genlayer.foundation](https://portal.genlayer.foundation/). It's where you record what you do for GenLayer and earn GenLayer Points (GLP) for it.

## Contents

1. [What GLP is, and what it isn't](#1-what-glp-is-and-what-it-isnt)
2. [The four categories](#2-the-four-categories)
3. [Connect your wallet and sign in](#3-connect-your-wallet-and-sign-in)
4. [Your profile and connected accounts](#4-your-profile-and-connected-accounts)
5. [Social tasks](#5-social-tasks)
6. [Missions](#6-missions)
7. [How to submit a contribution](#7-how-to-submit-a-contribution)
8. [What happens after you submit](#8-what-happens-after-you-submit)
9. [How points are worked out, type by type](#9-how-points-are-worked-out-type-by-type)
10. [Leaderboards and referrals](#10-leaderboards-and-referrals)
11. [The validator journey on Clarke](#11-the-validator-journey-on-clarke)
12. [Stewards and working groups](#12-stewards-and-working-groups)
13. [FAQ: the questions people actually ask](#13-faq-the-questions-people-actually-ask)
14. [From a validator's own experience (observed 2–5 December 2026)](#14-from-a-validators-own-experience-observed-25-december-2026)
15. [What this guide doesn't cover yet](#15-what-this-guide-doesnt-cover-yet)
16. [Sources](#16-sources)
17. [Checking this guide yourself](#17-checking-this-guide-yourself)

---

## 1. What GLP is, and what it isn't

GLP stands for GenLayer Points. You earn them when work you submit is accepted, when you finish certain social tasks, and through a few things the team awards directly (welcome rewards, testnet participation and similar).

The plain facts from the [GenLayer Points Program Terms & Conditions](https://portal.genlayer.foundation/glp/terms-and-conditions) (as of 5 December 2026):

- Points carry no monetary value. They are not legal tender, securities, or a substitute for currency.
- There is no guarantee they convert into tokens or anything else.
- You must be at least 18 (or the local age of majority).
- KYC or identity verification may be required to claim or redeem rewards.

Treat GLP as a record of your participation, not as money.

## 2. The four categories

Your points are tracked per category. The Portal's [How it works](https://portal.genlayer.foundation/how-it-works) page describes three paths you can follow, and the Points docs add a fourth role:

| Category | Who it's for | How you get in |
|---|---|---|
| **Builder** | People who deploy Intelligent Contracts, ship projects and write tools or docs. | Start submitting builder work. The Points docs say a Builder profile is created automatically once you have a non-onboarding builder contribution. |
| **Validator** | Node operators, and people on the road to running a node. | Start on the validator waitlist, then run a node on testnet Clarke (section 11). |
| **Community** | People who create content, join events and grow the community. | Do social tasks, missions and community contributions. |
| **Steward** | Trusted reviewers who accept or reject submissions. | Invitation only. You can't apply (section 12). |

## 3. Connect your wallet and sign in

1. Open [portal.genlayer.foundation](https://portal.genlayer.foundation/).
2. Click **Connect Wallet** (top right).
3. Pick the account in your wallet (MetaMask or another Web3 wallet) and connect it.
4. Sign the message your wallet shows you.

That signature is Sign-In With Ethereum (SIWE). Per the Points docs, it proves you own the address. It doesn't cost gas or allow access to your funds, and you don't need to hold any tokens to sign in.

**Safety tip:** signing in is a message signature, not a transaction. If your wallet ever asks you to approve a transaction or a token spend just to log in, stop and ask in Discord first.

## 4. Your profile and connected accounts

Your profile shows your total points, the breakdown by contribution type, your recent contributions and badges, and your referral link.

Connecting your social accounts matters for two reasons:

- Some things can't be done without them. For example, the Special Quests type requires both X and Discord to be connected, and most social tasks need the matching account (see the next section).
- Linking an account is itself rewarded. In the contribution-types list (as of 5 December 2026), **Link X Account** is worth 500 points, **Link Discord Account** is worth 500 points, and **Link GitHub Account** is worth 25 points.

## 5. Social tasks

Social tasks are quick, one-off actions that the Portal checks for you. You don't submit evidence for them; you click the task, do it, and the Portal verifies it.

Social tasks (as of 5 December 2026):

| Task | Points | Category | What you need |
|---|---|---|---|
| Add GEN to your CoinGecko portfolio | 1500 | Community | Click **Start task** first, then add GEN on [CoinGecko](https://www.coingecko.com/en/coins/genlayer). The task records the start, so do it in that order. |
| Connect Mochi on Telegram | 1000 | Community | Link your Portal account to Mochi, the GenLayer bot on Telegram, through [portal.genlayer.foundation/connect/mochi](https://portal.genlayer.foundation/connect/mochi). |
| Follow @GenLayer on X | 500 | Community | Your X account connected. |
| Join the GenLayer Discord | 500 | Community | Your Discord account connected. |
| Star the GenLayer boilerplate | 25 | Builder | Your GitHub account connected. |

Tasks come and go, so check the list on the Portal for the current set.

## 6. Missions

Missions are time-limited campaigns built on top of a contribution type. They show up on the dashboard and on the contribution-type pages. A mission has a start and end date, and it can limit how many times each person may submit.

Active missions (as of 5 December 2026):

| Mission | Built on | Points range | Per-person limit | Ends (UTC) |
|---|---|---|---|---|
| Join GenTopic on Telegram | Special Quests (Community) | 0 to 40 base points | 1 submission | 8 December 2026, 12:00 |
| Special Quest: The Road to Mainnet — Clarke | Special Quests (Community) | 0 to 40 base points | 1 submission | 14 December 2026, 12:00 |
| Internet Court: Partner Demo Lab | Projects (Builder) | 1 to 200 base points | none set | 12 December 2026, 23:59 |

Base points are multiplied by the type's multiplier (section 9). When you submit for a mission, pick the mission in the form so the reviewer sees which campaign your work is for.

## 7. How to submit a contribution

### The form, field by field

As of 5 December 2026, the form works like this:

1. **Contribution type.** Pick what you did. The list only shows types you can actually submit: a type marked "no" in the submit column of section 9 is awarded by the team and won't be in the list.
2. **Mission** (optional). If your work is for a mission, pick it.
3. **Contribution date.** The day you did the work. Future dates aren't allowed. The date matters, because the multiplier in force on that date is the one that applies.
4. **Description / notes** (optional, up to 1,000 characters). Say what you did and why it matters. A reviewer reads this first.
5. **Evidence.** Click **+ Add Evidence**. Each item has a short description and a URL. File uploads are disabled; all evidence must be URLs.
6. **reCAPTCHA.** Tick the box. It's required for every new submission and when you resubmit after a rejection. The token expires after 2 minutes, so tick it last, right before you press submit. Editing an existing submission doesn't need reCAPTCHA.

### Evidence URL types and what they accept

The Portal recognises the link type from the URL itself. These are the patterns the API publishes (as of 5 December 2026), in plain English:

| Evidence type | What a valid link looks like |
|---|---|
| X Post | `x.com/<user>/status/<number>` or `twitter.com/<user>/status/<number>` |
| Telegram Message | A message in the public GenLayer group only: `https://t.me/genlayer/<number>` |
| Youtube Short | Shorts links only: `youtube.com/shorts/<id>` (with `www.` or `m.` allowed). A normal `watch?v=` link doesn't match this type. |
| GitHub Repository | The repo root: `github.com/<owner>/<repo>` with nothing after it |
| GitHub File | A file view: `github.com/<owner>/<repo>/blob/...` |
| GitHub Pull Request | `github.com/<owner>/<repo>/pull/<number>` |
| GitHub Issue | `github.com/<owner>/<repo>/issues/<number>` |
| GenLayer Studio Contract | `studio.genlayer.com/?import-contract=0x...` with a full 40-hex-character address |
| GenLayer Explorer Contract | `explorer-<network>.genlayer.com/address/0x...` or `scan.bradbury.genlayer.com/address/0x...`, with a full 40-hex-character address |
| CoinMarketCap Post | `coinmarketcap.com/community/post/<number>` (a language prefix such as `/en/` and `share/` are allowed) |
| Other | Any URL that doesn't match the types above |

Some types narrow this list. As of 5 December 2026:

- **Projects** (Builder) requires a GitHub Repository link.
- **Special Quests** (Community) accepts only X, Telegram, Youtube Short, CoinMarketCap and Other links, lists X, Telegram, Youtube Short and CoinMarketCap as its required evidence types, and needs X and Discord connected.

Before you submit, open every link in a private/incognito window. If it needs a login (a private repo, a members-only page), the reviewer can't see it and can't accept it.

### Weekly caps

Some types limit how many times one person can submit per week. As of 5 December 2026:

| Type | Weekly cap per person |
|---|---|
| Intelligent Contracts (Builder) | 2 |
| Projects (Builder) | 2 |
| Milestones (Builder) | 1 |

No other contribution type shows a weekly cap in the API as of 5 December 2026. Missions can add their own per-person limit on top (section 6).

## 8. What happens after you submit

Your submission moves through these states:

| State | What it means | What you can do |
|---|---|---|
| **Pending Review** | It's in the queue for a steward. | You can still edit it, but editing sends it back to the start of Pending Review. |
| **More Information Needed** | The steward wants more detail or better evidence. | Read their message, edit the submission, add what they asked for, and save. |
| **Accepted** | Approved. Points are awarded. | Nothing. It's final. |
| **Rejected** | Not approved. | Read the steward's reason, fix the problem, and submit again as a new submission (reCAPTCHA again). |

You can only edit submissions that are Pending Review or More Information Needed.

## 9. How points are worked out, type by type

The formula from the Points docs:

> **GLP = base points × the type's multiplier**

- A reviewer awards base points inside the type's range.
- The multiplier is the one in force on your **contribution date**, and it's frozen into your score. Once awarded, your points never go down, even if the multiplier changes later.

So a submission worth 10 base points on a type with a 50× multiplier is worth 500 GLP.

The tables below come from the contribution-types API (as of 5 December 2026). "Max GLP" is max base points × multiplier. "Submit?" says whether you can pick the type in the form; "no" means the team awards it.

### Validator types (as of 5 December 2026)

| Type | ID | Base points | Multiplier | Max GLP | Submit? |
|---|---|---|---|---|---|
| 3rd party integrations | 13 | 1–20 | 50× | 1000 | yes |
| Adversarial Testing | 17 | 1–20 | 30× | 600 | yes |
| Benchmarks | 21 | 1–10 | 50× | 500 | yes |
| Blog Post | 8 | 1–10 | 20× | 200 | yes |
| Bug Report | 4 | 1–10 | 20× | 200 | yes |
| Community outreach | 27 | 1–10 | 20× | 200 | yes |
| Community Support | 24 | 1–30 | 5× | 150 | yes |
| Create Intelligent Contracts | 29 | 1–10 | 50× | 500 | yes |
| Documentation | 19 | 1–10 | 20× | 200 | yes |
| Educational Content | 23 | 1–20 | 20× | 400 | yes |
| Explorer | 11 | 1–3 | 500× | 1500 | yes |
| Gas Fees Simulator Tests | 22 | 1–2 | 500× | 1000 | yes |
| Grayboxing | 18 | 1–20 | 50× | 1000 | yes |
| In person events | 28 | 1–20 | 50× | 1000 | yes |
| Marketing & Networking | 26 | 1–30 | 10× | 300 | yes |
| Meta Contributions | 31 | 1–10 | 10× | 100 | yes |
| Network Dashboard | 12 | 1–10 | 150× | 1500 | yes |
| Replicate Labs Testnet tests | 15 | 1–20 | 20× | 400 | yes |
| Research & Analysis | 20 | 1–20 | 100× | 2000 | yes |
| Resource Creation | 25 | 1–20 | 20× | 400 | yes |
| Tooling for running a Validator | 14 | 1–20 | 50× | 1000 | yes |
| Validator failover | 16 | 1–20 | 20× | 400 | yes |
| Backer | 10 | 1–1 | 500× | 500 | no |
| Geographic Distribution | 30 | 1–10 | 100× | 1000 | no |
| Node Upgrade | 3 | 1–4 | 10× | 40 | no |
| Testnet | 1 | 1–1 | 200× | 200 | no |
| Testnet Asimov | 2 | 1–1 | 200× | 200 | no |
| Testnet Asimov: Phase 2 | 7 | 1–1 | 200× | 200 | no |
| Testnet Asimov: Phase 3 | 32 | 1–1 | 200× | 200 | no |
| Testnet Bradbury | 82 | 1–1 | 200× | 200 | no |
| Uptime | 6 | 1–1 | 1× | 1 | no |
| Validator | 5 | 1–1 | 200× | 200 | no |
| Validator Logs | 9 | 1–20 | 5× | 100 | no |
| Validator Waitlist | 33 | 0–0 | 1× | 0 | no |
| Validator Welcome | 51 | 0–0 | 1× | 0 | no |

### Builder types (as of 5 December 2026)

| Type | ID | Base points | Multiplier | Max GLP | Submit? |
|---|---|---|---|---|---|
| Intelligent Contracts | 52 | 0–10 | 50× | 500 | yes |
| Milestones | 47 | 1–200 | 20× | 4000 | yes |
| Projects | 41 | 1–200 | 20× | 4000 | yes |
| Builder | 35 | 0–100 | 1× | 100 | no |
| Builder Council | 46 | 0–25 | 20× | 500 | no |
| Builder Welcome | 34 | 0–0 | 1× | 0 | no |
| Community Building | 40 | 1–50 | 50× | 2500 | no |
| Documentation | 42 | 1–50 | 20× | 1000 | no |
| Early Contribution | 36 | 1–30 | 100× | 3000 | no |
| Educational Content | 37 | 1–30 | 20× | 600 | no |
| Link GitHub Account | 49 | 25–25 | 1× | 25 | no |
| Project Review Reward | 53 | 0–100 | 1× | 100 | no |
| Research & Analysis | 38 | 1–50 | 50× | 2500 | no |
| Security Research & Reports | 65 | 0–500 | 10× | 5000 | no |
| Tools & Infrastructure | 39 | 1–50 | 50× | 2500 | no |

### Community types (as of 5 December 2026)

| Type | ID | Base points | Multiplier | Max GLP | Submit? |
|---|---|---|---|---|---|
| Special Quests | 45 | 0–40 | 250× | 10000 | no |
| Community Building | 48 | 0–100 | 100× | 10000 | no |
| Community welcome reward | 64 | 3000–3000 | 1× | 3000 | no |
| Link Discord Account | 44 | 500–500 | 1× | 500 | no |
| Link X Account | 43 | 500–500 | 1× | 500 | no |
| Community Welcome | 50 | 0–0 | 1× | 0 | no |
| Rally | 81 | 0–0 | 1× | 0 | no |
| Builders Quiz | 56 | 1–100000 | 1× | 100000 | no |
| Community Event | 63 | 1–100000 | 1× | 100000 | no |
| GenFren Quiz | 57 | 1–100000 | 1× | 100000 | no |
| GenLayer Brain Game | 54 | 1–100000 | 1× | 100000 | no |
| Genviews Photography Contest | 59 | 1–100000 | 1× | 100000 | no |
| Karaoke & Open Mic | 58 | 1–100000 | 1× | 100000 | no |
| Monthly Contributor Highlights | 62 | 1–100000 | 1× | 100000 | no |
| Neurocreative Contest | 60 | 1–100000 | 1× | 100000 | no |
| Regional Quiz | 61 | 1–100000 | 1× | 100000 | no |
| Trivia Quiz | 55 | 1–100000 | 1× | 100000 | no |

How to read the community table: the quiz, contest and event rows have a very wide range and are awarded by the team, not submitted through the form. Special Quests is marked as not submittable in the API, but the two community missions in section 6 are built on it, so that's the way in.

The API also lists a few hackathon award types and two temporary test entries. They are in the snapshot's notes but left out of these tables because a newcomer can't earn them through the form.

## 10. Leaderboards and referrals

### Leaderboards

The Portal has these leaderboards (as of 5 December 2026):

- **Validator**, ranked by total points
- **Builder**, ranked by total points
- **Validator Waitlist**, ranked by total points
- **Validator Waitlist Graduation**, ranked by graduation date

Only users whose profile is visible appear on a leaderboard.

### Referrals

From the Portal's [Referral Program](https://portal.genlayer.foundation/referral-program) page (as of 5 December 2026):

- Your referral link is on your profile and is tied to your account.
- You receive 10% of your referrals' eligible Builder and Validator contribution points, with no cap.
- Community points are handled separately from referrals.

## 11. The validator journey on Clarke

The Portal's front page puts it simply: start your validator journey on testnet Clarke and follow the road to Mainnet. Here's the path, in order.

1. **Join the waitlist.** The Points docs say you join from **Validators > Waitlist** with a complete profile, and that higher-ranking participants are prioritised for validator slots, so keep contributing while you wait. There's a Validator Waitlist leaderboard (section 10).
2. **Get test GEN.** The [testnet faucet](https://testnet-faucet.genlayer.foundation) gives 100 GEN per claim, once every 7 days, and requires 0.1 ETH on Ethereum, L2s or Sepolia in the wallet. It serves Clarke and Bradbury Phase 3, which run on the same chain (chain ID 4221). (As of 5 December 2026.)
3. **Run the node.** Follow the official [Run a Validator](https://docs.genlayer.com/validators/setup-guide) guide. Two wallets matter here: the **owner**, the only address that can withdraw staked funds (keep it in a cold wallet), and the **operator**, the hot wallet on your server that signs blocks. The docs say never to transfer the owner key to the server.
4. **Register with a small stake if you need to.** The protocol default minimum self-stake for a validator is 42,000 GEN on testnet (as of 5 December 2026). In epoch 0 that minimum is not enforced, so you can register with less. But a validator below the minimum stays registered and inactive: at epoch 2, only validators at or above the minimum are selected. The setup guide also warns that 42,000 GEN is a protocol default, not a guaranteed current network setting; check the live value with `genlayer staking epoch-info`.
5. **Top up.** In epoch 0, top-ups take effect immediately. There's no minimum size for an additional deposit, so you can top up in steps. Reach the minimum before epoch 2 if you want to be in the first live set.
6. **Link your validator to your Portal profile.** The Points docs describe a "Link to Operator Wallet" step on your profile that enables automatic uptime tracking, and they note the operator wallet is not the wallet you sign in to the Portal with. Follow the wording your profile page shows today.
7. **Earn validator points.** Uptime, the testnet participation types and Node Upgrade aren't submitted through the form; the submittable validator types in section 9 are where your own work goes.

Once you're running, the normal staking rules apply: deposits activate after the epoch +2 rule, and stake you withdraw is locked for 7 epochs before you can claim it (as of 5 December 2026).

## 12. Stewards and working groups

### Stewards

Stewards are the reviewers. For each submission they choose Accept, Reject or More Info, and (as of 5 December 2026) they aim to review within 24–48 hours when possible. They only review the contribution types they've been given permission for.

You can't apply to be a steward. Steward roles are invitation only: the team invites people who have built a reputation through strong contributions. The stewards list in the API (as of 5 December 2026) shows 16 entries, with roles named Reviewer, Senior Reviewer, Staff and Admin.

### Working groups

Working groups are smaller teams that take on specific areas. Membership is tied to a Discord role: the API lists every group's membership mode as `discord_role`, together with the name of the role in the GenLayer Discord.

Working groups (as of 5 December 2026):

| Working group | Discord role | Participants |
|---|---|---|
| Builders WG | `builder-wg` | 22 |
| Monitoring WG | `Monitoring` | 4 |
| Portal WG | `portal-wg` | 12 |

Missions are sometimes run by a working group: the Internet Court: Partner Demo Lab mission in section 6 is a Builders Working Group mission.

## 13. FAQ: the questions people actually ask

**How much GEN do I need to run a Clarke validator?**
The minimum self-stake is 42,000 GEN (as of 5 December 2026; it's a protocol default that governance can change). Check the live value with `genlayer staking epoch-info` before you plan around it.

**Can I register with less than 42,000 GEN?**
Yes, in epoch 0, because the minimum isn't enforced then. Your validator will be registered but inactive. It only joins the active set once its self-stake is at or above 42,000 GEN (as of 5 December 2026). Top up before epoch 2 to be in the first live set.

**What's the minimum to delegate?**
42 GEN per validator, counted as your total delegation to that validator (as of 5 December 2026). Delegations made in epoch 0 aren't checked against that minimum.

**How often can I use the faucet?**
Once every 7 days, 100 GEN per claim, and the wallet needs 0.1 ETH on Ethereum, L2s or Sepolia (as of 5 December 2026).

**My submission has been Pending for days. What do I do?**
Stewards aim for 24–48 hours when possible (as of 5 December 2026), but queues get long. Don't keep editing it: every edit sends it back to the start of Pending Review. Check your links still open in a private window, then ask in the [GenLayer Discord](https://discord.gg/genlayerlabs).

**I can't find the type I want in the form.**
Only submittable types appear. Many types in section 9 are awarded by the team ("no" in the Submit column), and some are reached through a mission.

**My link was rejected as the wrong type.**
Check it against the patterns in section 7. The usual culprits: a normal YouTube video (only Shorts match the Youtube Short type), a Telegram link from a group other than `t.me/genlayer`, or a GitHub repo link with a path after the repo name (that's a File, PR or Issue link, not a Repository link).

**reCAPTCHA failed.**
The token lasts 2 minutes (as of 5 December 2026). Fill in everything first, tick the box last, and submit straight away.

**Do my points drop if the multiplier changes?**
No. Your points are frozen at the multiplier in force on your contribution date.

**Are GLP worth money?**
No. The terms say points carry no monetary value and there's no guarantee they convert into anything.

**Where do I get help?**
The [GenLayer Discord](https://discord.gg/genlayerlabs). For validator setup, the official [Run a Validator](https://docs.genlayer.com/validators/setup-guide) guide first.

## 14. From a validator's own experience (observed 2–5 December 2026)

> **First-hand observation, not documentation.** Everything in this section is what I saw myself while running a Clarke validator and using the Portal between 2 and 5 December 2026. None of it comes from official docs, the screens may change, and `verify.py` only checks that this section is present and labelled. If the Portal or the team says something different, go with them.

**Manage wallets.** Your primary wallet is the one you sign in with. Under **Manage wallets → Add wallet** you can link more wallets, for example a validator owner wallet. Each wallet you add has to sign in a browser wallet such as MetaMask. So a wallet whose key exists only on a server has to be imported into a browser wallet before it can be linked.

**Evidence URLs.** The submit form rejects an evidence URL that has already been used, with the message "already submitted url". Each submission needs its own link.

**Appeals.** A submission record carries appeal fields: `can_appeal`, `appeal_due_at`, `has_appeal` and `appeal_reason`. I saw these in the signed-in my-submissions API response. That suggests a rejected submission may be appealable until its due date, so check your submission page before you give up on one.

**The "Running node not confirmed" banner.** On the Validator Journey page, a Clarke validator card can show "Running node not confirmed" until GenLayer's monitoring receives metrics and logs from the node (the Alloy monitoring profile). A common cause is a firewall rule that blocks the node's metrics port from the monitoring container. The fix for that case is in the kit's troubleshooting doc: [Running node not confirmed / metrics not reaching monitoring](../TROUBLESHOOTING.md#7-running-node-not-confirmed--metrics-not-reaching-monitoring).

**Support tickets.** In the GenLayer Discord, the `#support` channel has an "Open Ticket" message with buttons for Team Assistance, Partnership and Dev-support. Each account can have one ticket open at a time; clicking again links you to the ticket you already have. Ticket channels don't accept file attachments, and the server's filter blocks some links, so describe things in text.

## 15. What this guide doesn't cover yet

I only wrote down what I could confirm from a public source or see for myself by 5 December 2026. One topic is left out for now: how a working-group Discord role is granted. If you know where that's documented publicly, tell me in Discord and I'll add it.

## 16. Sources

Portal API (public, read-only, no login), captured 5 December 2026. The snapshots are in [`data/`](data/):

- Contribution types: <https://portal-admin.genlayer.foundation/api/v1/contribution-types/> → [`data/contribution-types-2026-12-05.json`](data/contribution-types-2026-12-05.json)
- Missions: <https://portal-admin.genlayer.foundation/api/v1/missions/> → [`data/missions-2026-12-05.json`](data/missions-2026-12-05.json)
- Social tasks: <https://portal-admin.genlayer.foundation/api/v1/social-tasks/> → [`data/social-tasks-2026-12-05.json`](data/social-tasks-2026-12-05.json)
- Working groups: <https://portal-admin.genlayer.foundation/api/v1/stewards/working-groups/> → [`data/working-groups-2026-12-05.json`](data/working-groups-2026-12-05.json)
- Stewards (summary only, no names): <https://portal-admin.genlayer.foundation/api/v1/stewards/> → [`data/stewards-summary-2026-12-05.json`](data/stewards-summary-2026-12-05.json)
- Leaderboard types: <https://portal-admin.genlayer.foundation/api/v1/leaderboard/types/> → [`data/leaderboard-types-2026-12-05.json`](data/leaderboard-types-2026-12-05.json)

Portal pages:

- [GenLayer Portal](https://portal.genlayer.foundation/)
- [How GenLayer Portal Works](https://portal.genlayer.foundation/how-it-works)
- [GenLayer Referral Program](https://portal.genlayer.foundation/referral-program)
- [GenLayer Points Program Terms & Conditions](https://portal.genlayer.foundation/glp/terms-and-conditions)

GenLayer Points documentation (the docs of the open-source `genlayer-foundation/points` repo, mirrored on Mintlify):

- [Quickstart](https://www.mintlify.com/genlayer-foundation/points/quickstart)
- [Categories](https://www.mintlify.com/genlayer-foundation/points/concepts/categories)
- [Contributions](https://www.mintlify.com/genlayer-foundation/points/concepts/contributions)
- [Points system](https://www.mintlify.com/genlayer-foundation/points/concepts/points-system)
- [Submitting contributions](https://www.mintlify.com/genlayer-foundation/points/guides/submitting-contributions)
- [Evidence guidelines](https://www.mintlify.com/genlayer-foundation/points/guides/evidence-guidelines)
- [Validators](https://www.mintlify.com/genlayer-foundation/points/guides/validators)
- [Stewards](https://www.mintlify.com/genlayer-foundation/points/guides/stewards)
- [Contributions API](https://www.mintlify.com/genlayer-foundation/points/api/contributions)

GenLayer documentation:

- [Staking Contract Guide](https://docs.genlayer.com/developers/staking-guide.md)
- Epoch Zero, Networks and Run a Validator, read from `genlayerlabs/genlayer-docs` at commit `264e880c4b432e29166db62d8d6d6266b65ebfd5` (`pages/validators/epoch-zero.mdx`, `pages/developers/networks.mdx`, `pages/validators/setup-guide.mdx`)
- [Testnet faucet](https://testnet-faucet.genlayer.foundation)

The exact sentences each claim rests on, with their source, are in [`data/sources-2026-12-05.json`](data/sources-2026-12-05.json).

## 17. Checking this guide yourself

```
python3 verify.py
```

`verify.py` uses only the Python standard library. It checks every number in this guide against the snapshots in `data/`, checks that each number that can change carries "as of 5 December 2026", checks that no number in the guide is left unchecked, and checks the file hashes in `MANIFEST.sha256`. It prints `N/N checks passed` and exits non-zero on any failure.

To re-check the GenLayer docs quotes against the pinned docs commit, pass a checkout of `genlayerlabs/genlayer-docs` at `264e880c4b432e29166db62d8d6d6266b65ebfd5`:

```
python3 verify.py --docs /path/to/genlayer-docs
```
