# Launch review

Is the assistant ready? This page is the answer of this project, for version 0.26.0. It goes through the open points of the [production standard](PRODUCTION_STANDARD.md), and says what must happen before which step.

AI agents and the author of this project did this review. Nobody from outside has checked it. **The last decision belongs to a person in your company** who knows your data and your laws.

## Decision

| For what | Decision | Why |
|---|---|---|
| **Learning, and trying it out** | Yes | Everything runs on one computer, with invented documents |
| **A trial** with a small group, and documents that are not confidential | Yes, after the list "Before the trial" | All features are built and tested, but never on a real server with real people |
| **The whole company,** also with confidential documents | Not yet | The list "Before everybody may use it" is open. Most of it needs your server, your login or your people |

This is why the version is still 0.26.0, and not 1.0.0. We change that when somebody has run it on a real server and the second list is done.

## Before the trial

| What | Who |
|---|---|
| Install it on your server, and open it with your own address. The certificate must work without a warning ([how](DEPLOYMENT.md)) | The person who runs the server |
| Connect your login, and try it with somebody who may **not** enter, too | The same person, with whoever looks after the login |
| Choose the model. Measure its answers with [your own questions](../lessons/03_measure_quality/README.md), on a computer with the whole project and not on the server, and [its speed](CAPACITY.md) | Somebody who knows the handbook |
| Check who may read which folder in `access.toml` | The owners of the documents |
| Fill in the first table of [When something breaks](INCIDENTS.md) | The person who runs the server |
| Make a backup, and bring it back on **another** computer | The same person |
| With a hosted model: read the contract. The provider gets the questions, and pieces of your documents. Set a limit for the bill there | Data protection, and whoever pays |
| Decide who looks at **Tickets** and **Leave** each day, because nobody gets a message. Or leave `LOGIN_HELP_DESK` and `LOGIN_LEAVE_APPROVERS` empty, which turns them off | Whoever invites the people |
| Turn the [monitoring](DEPLOYMENT.md#watch-it) on, and look at it every day | The person who runs the server |
| Name the person who installs updates. Only the newest version gets security repairs | The same person |
| Tell the people: it makes mistakes, and the page of the handbook beside the answer counts | Whoever invites them |

## Before everybody may use it

| What is open | Why it matters | Who |
|---|---|---|
| Alerts reach a person | Today, somebody must look at a page to see them | The person who runs the server |
| Something outside watches the server | If the whole server is off, our monitoring is off too, and no alert comes | The same person |
| A firewall that lets the server and the worker reach only the models and the login | Somebody who has broken in could send documents out | The same person |
| Protection against a flood of requests from thousands of computers, if the internet can reach the server | Our limits count one person or one address | Your provider |
| A copy of the backups on another computer | A fire, or somebody who breaks in, destroys both | The person who runs the server |
| A test by security people who have not built it | We may have missed the same thing twice | Your security team, or a company that does this |
| A review of data protection | We store questions, answers, names, e-mail addresses, requests for leave, and who has read what. Your country has rules for this, and perhaps a works council must agree | Data protection |
| A try with a real screen reader, in Firefox and in Safari | We have only tested in Chrome | Us, or you |
| Full answers with a paid provider, if you use one | We had no key. We tested the formats with a stand-in | Us, or you |
| The quality of the search with your real handbook | Our exam has a tiny one. Among many similar pages, the right one is harder to find | Somebody who knows the handbook |
| Every manager sees and decides the leave of **everybody** | We do not know who leads whom. In a large company, this is a problem for data protection too. Otherwise turn it off | You decide, and then perhaps us |
| Your people do not write in English | The fixed sentences, the small reranker, and the words for tickets and leave are English | Us, or you |
| Scanned documents, if you have any | They are refused today | Us |
| What the people in the trial rated as unhelpful | Our exam has our questions, not yours | Somebody who knows the handbook |

## Risks that stay

No list makes these go away. Somebody must know them, and accept them with their name.

| Risk | How large | What limits it |
|---|---|---|
| **An answer is wrong** | In our exam, 59 of 66 answers of the small model were right, and 17 of 21 when it was a follow-up question | Every answer shows its page. Without a real source, it is not shown. A stronger model should make fewer mistakes, but measure it |
| **A document gives orders to the model** | 8 of our 19 attacks still work, and 6 of them do harm, such as a false number of weeks | Only chosen people may add documents, and the model that reads them cannot do anything but write ([lesson 17](../lessons/17_defending_against_attacks/README.md)) |
| **Somebody takes over the server** | They can read the whole handbook and all conversations, change uploaded documents, act in the name of others, and send data out. With the whole computer, they can also read and delete the backups on it | Few rights for each program, one door to the outside, updates, and a scan every night ([security review](SECURITY_REVIEW.md)) |
| **You lose up to one day** | What came after the last backup | A backup each day, and an alert if there is none |
| **Whoever runs the server can read everything** | Also conversations. And they can change the record of who has read what | Few people with this right. Copy the record to a system that others run |
| **After a restore, deleted and blocked people are back** | Until somebody repeats it by hand | [Step 5 of the restore](INCIDENTS.md#bring-a-backup-back) |
| **There is only one server** | While it is down, nobody can ask | The handbook itself still exists. [Steps](INCIDENTS.md) to bring it back |
| **More people than places** | They must try again | The limits on [one page](CAPACITY.md), and an alert |

## Afterwards

Do this review again when you change the model, when confidential documents come in, and at least once a year. In the first weeks of a trial, look at the [ratings](../lessons/21_monitoring_and_feedback/README.md) each week. If you stop the trial, decide what happens to the stored conversations.
