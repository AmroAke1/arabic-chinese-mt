# Pivot failures traced through the English

Ten pivot failures from the NLLB baseline (FLORES+ devtest), found with `src/trace_pivot.py`
(`results/pivot_trace.csv`) and checked by hand. Each pivot output keeps its English string
(`english_pivot`), so we can see which step made the error:

- **Step 1:** source → English was already wrong.
- **Step 2:** the English was fine; English → target broke it.

Texts are from FLORES+ (CC BY-SA 4.0). IDs are FLORES+ devtest IDs.

## The biggest problem: Chinese output stops at a comma

| Direction | Direct | Pivot | Adapter |
| --- | --- | --- | --- |
| ar-zh | 158 | 227 | 0 |
| zh-ar | 0 | 3 | 0 |

Outputs that end with a comma (out of 1,012), i.e. the decoder stopped mid-sentence. This is a known
weakness of NLLB-200-distilled-600M when writing Chinese (reported on the model's Hugging Face discussion page,
#37). The pivot is hit harder than direct (227 vs 158), because its English → Chinese step adds a second chance
to stop early. Our LoRA adapter, trained on Arabic–Chinese pairs with Chinese punctuation, removes it completely.
Any comparison of direct and pivot into Chinese is partly a comparison of how often each one gets cut off.

## Ten traced failures

### 1. ar-zh, ID 0: Step 2: sentence cut at a comma

| | |
| --- | --- |
| Source | أضاف قائلاً، "لدينا الآن فئران تبلغ من العمر 4 أشهر التي كانت تعاني في السابق من مرض السكري، ولكنها لم تعد تعاني منه الآن. |
| English (pivot) | He added, "We now have four-month-old mice that used to have diabetes, but they don't have it anymore. |
| Pivot output | 他补充说:"我们现在有4个月的小鼠曾经患有糖尿病, |
| Direct output | 他补充说:"我们现在有一个4个月的老鼠,以前患有糖尿病,但现在没有. |
| Reference | 他补充道：“我们现在有 4 个月大没有糖尿病的老鼠，但它们曾经得过该病。” |

The English is complete (the mice *used to have* diabetes *but don't anymore*). The Chinese step stops at the comma, so the pivot output says only that the mice used to have diabetes: the main claim of the sentence is gone. Direct keeps both halves.

### 2. ar-zh, ID 51: Step 2: sentence cut at a comma

| | |
| --- | --- |
| Source | يحذر من أنه لا أحد يمكنه ضمان أن أي مسار عمل في هذه اللحظة في العراق سيؤدي إلى وقف الحرب الطائفية أو العنف المتزايد أو الانحدار نحو الفوضى. |
| English (pivot) | He warns that no one can guarantee that any course of action at this moment in Iraq will stop sectarian war or escalating violence or lead to chaos. |
| Pivot output | 他警告说,没有人能保证, |
| Direct output | 他警告说,没有人能保证,目前伊拉克的任何行动都会导致种族战争,暴力或混乱. |
| Reference | 报告警告称，没有人能保证目前在伊拉克采取的任何行动能够阻止宗派战争、不断增长的暴力或走向混乱。 |

The English is complete and correct. The Chinese step stops after “no one can guarantee,”, so the warning has no content. Direct is complete but reverses the meaning (actions that *lead to* war instead of *stop* it), so both routes fail here, in different ways.

### 3. ar-zh, ID 101: Step 2: the numbers are dropped

| | |
| --- | --- |
| Source | مع ذلك، فإن النسبة المئوية لمرض السلّ شديد المقاومة للأدوية في إجمالي مجموعة المصابين بالسلّ ما تزال مُنخفضة؛ حيث يُصاب 6000 من إجمالي 330000 شخص في أي لحظة محددة بجنوب إفريقيا. |
| English (pivot) | However, the percentage of highly drug-resistant TB in the total TB population is still low, with 6,000 out of a total of 330,000 people infected at any given time in South Africa. |
| Pivot output | 然而,总结结核病人口中抗药性结核病的比例仍然很低. |
| Direct output | 然而,全球结核病患者中抗药性结核病的百分比仍然很低,南非每一刻就有6000人患结核病. |
| Reference | 然而，广泛耐药结核病在整个结核病患者群体中所占的比例似乎仍然很低；在南非，在任意特定时刻，总计 33 万人中只有 6000 人感染。 |

The English keeps “6,000 of a total of 330,000”. The Chinese step ends the sentence after “still low”, so both numbers disappear.

### 4. ar-zh, ID 564: Step 2: number off by a factor of ten

| | |
| --- | --- |
| Source | عُثر على فصائل ذات قدمين في حفريات أسترالوبيثكس من 4.2 إلى 3.9 مليون سنةٍ مضت، على الرغم من أن ساحيلانثروبوس قد يكون قد مشى على قدمين منذ سبعة ملايين سنةٍ. |
| English (pivot) | Two-legged specimens were found in Australopithecus fossils from 4.2 to 3.9 million years ago, although coastal Anthropus may have walked on two feet seven million years ago. |
| Pivot output | 在4200万至3900万年前的澳大利亚类化石中发现了双腿的样本,尽管7000万年前沿海人类可能在两英尺前行走. |
| Direct output | 在4.2至3.9亿年前的阿斯特罗比特克斯化石中发现了双脚的物种,尽管亚特罗波斯可能在700万年前行走了两脚. |
| Reference | 人们在 420 万至 390 万年前的南方古猿化石中发现了双足特化的现象，尽管乍得沙赫人（Sahelanthropus）可能早在 700 万年前就已经用双腿行走了。 |

The English says 4.2 to 3.9 million years ago. The Chinese says 4200万至3900万年前: 42 to 39 million years ago, ten times too old (and “seven million” becomes 7000万, 70 million). The English was right, so the error is in the English → Chinese step. Direct is even worse here: 4.2至3.9亿 is 420 to 390 million. Numbers written with 万 and 亿 (ten thousand, hundred million) are a trap for both routes.

### 5. ar-zh, ID 50: Step 2: the time changes

| | |
| --- | --- |
| Source | قدمت مجموعة دراسة العراق تقريرها في الساعة ١٢:٠٠ بتوقيت جرينتش اليوم. |
| English (pivot) | The Iraq Study Group submitted its report at 12:00 GMT today. |
| Pivot output | 伊拉克研究小组今天晚上12点提交了报告. |
| Direct output | 伊拉克研究小组今天在格林奇时间12点提交了报告. |
| Reference | 伊拉克研究小组于格林尼治时间 (GMT) 今天 12 点提交了报告。 |

The English says “at 12:00 GMT today”. The Chinese says 今天晚上12点 (“tonight at 12”), midnight instead of noon, and drops GMT.

### 6. ar-zh, ID 278: Both steps: wrong word sense, then the speaker is dropped

| | |
| --- | --- |
| Source | وقال نائب المفتش العام دي. كي. أريا، "اعتقلنا خمسة أشخاص اغتصبوا المرأة السويسرية واستعدنا هاتفها المحمول والكمبيوتر المحمول". |
| English (pivot) | Deputy Inspector General D.K. Arya said, "We arrested five people who raped a Swiss woman and restored her cell phone and laptop". |
| Pivot output | "我们逮捕了5名强奸瑞士妇女并恢复了她的手机和笔记本电脑的人. |
| Direct output | 副检察长D.K. Arya说:"我们逮捕了5名强奸瑞士妇女的人, |
| Reference | 副总警监埃利亚（D K Arya）称：“我们逮捕了 5 名强奸这位瑞士妇女的人，并找到了她的手机和笔记本电脑。” |

Step 1 renders استعدنا (“we recovered”) as “restored”, and the Chinese copies that sense (恢复, restore). Step 2 also drops “Deputy Inspector General D.K. Arya said”, so the quote has no speaker. Direct keeps the speaker but is cut at a comma.

### 7. ar-zh, ID 717: Both steps: wrong word in English, then cut

| | |
| --- | --- |
| Source | إلى جانب صعوبة الوصول إليها نسبياً، أصبحت "تمبوكتو" تُستخدم كمجاز للأراضي الغريبة البعيدة. |
| English (pivot) | In addition to being relatively hard to reach, Timbuktu is now being used as a haven for faraway alien lands. |
| Pivot output | 除了相对难以到达, |
| Direct output | 除了它相对难以获得之外,Tembuktu也被用作远方的陌生土地. |
| Reference | 又因为相对偏僻，“廷巴克图”被用来比喻遥远的异国他乡。 |

Step 1 turns مجاز (“metaphor”) into “haven”, which changes the meaning. Step 2 then stops at the first comma, so almost nothing is left.

### 8. ar-zh, ID 8: Step 2: a name left in English letters

| | |
| --- | --- |
| Source | في أواخر عام 2017، ظهر "سيمينوف" على قناة التسوق التلفزيونية كيو في سي. |
| English (pivot) | In late 2017, Seminoff appeared on the TV shopping channel QVC. |
| Pivot output | 在2017年底,Seminoff出现在电视购物频道QVC上. |
| Direct output | 2017年底,塞米诺夫出现在电视购物频道QVC上. |
| Reference | 2017 年年末，西米诺夫出现在 QVC 电视销售频道。 |

The English spells the name “Seminoff”; the Chinese step copies it in Latin letters. Direct writes it in Chinese characters (塞米诺夫; the reference has 西米诺夫).

### 9. ar-zh, ID 23: Step 2: names copied or translated word by word

| | |
| --- | --- |
| Source | تلقت أغنيتان من الفيلم، تجربة أداء (The Fools Who Dream) وCity of Stars، ترشيحات لأفضل أغنية أصلية. تلقى استوديو Lionsgate 26 ترشيحاً — أكثر من أي استوديو آخر. |
| English (pivot) | Two songs from the film, The Fools Who Dream and City of Stars, received nominations for Best Original Song. Lionsgate received 26 nominations  more than any other studio. |
| Pivot output | 这部电影的两个歌曲,The Fools Who Dream和City of Stars,获得了最佳原创歌曲提名.狮子宫获得了超过其他任何工作室的26个提名. |
| Direct output | 两首电影歌曲"The Fools Who Dream"和"City of Stars"获得最佳原创歌曲提名. |
| Reference | 该电影的两首歌曲《追梦痴子心》和《星光之城》获得了最佳原创歌曲的提名。狮门影业获得了 26 项提名，比其他任何一家工作室都要多。 |

The song titles stay in English letters, and the studio name Lionsgate becomes 狮子宫 (“Lion Palace”) instead of 狮门影业. Direct keeps the titles in quotes but drops the whole second sentence (cut).

### 10. zh-ar, ID 213: Step 1: a TV title mistranslated, then copied into Arabic

| | |
| --- | --- |
| Source | 20 世纪 80 年代，他在《出租车》、《欢呼》以及《特蕾西·厄尔曼秀》等节目工作。 |
| English (pivot) | In the 1980s, he worked on such shows as Taxi Cheerleaders, Cheerleaders and The Tracy Elman Show. |
| Pivot output | في ثمانينيات القرن الماضي، عمل على برامج مثل Taxi Cheerleaders، Cheerleaders و The Tracy Elman Show. |
| Direct output | في الثمانينات من القرن العشرين، كان يعمل في برامج مثل "تيكسي" و "تيكسي" و "تيكسي" و "تيكسي" و "تيكسي" و "تيكسي" و "تيكسي" و "تيكسي" و "تيكسي" و "تيكسي" و "تيكسي" و "تيكسي" و "تيكسي" و "تيكسي" و "تيكسي" و "تيكسي". |
| Reference | وخلال الثمانينيات من القرن الماضي، عمل في عروض مثل تاكسي و تشيرز وذا تريسي أولمان شو. |

《欢呼》 is the show *Cheers*; step 1 writes “Taxi Cheerleaders, Cheerleaders”, and step 2 copies these English titles into the Arabic in Latin letters. Direct fails differently: it repeats تيكسي over and over (a decoding loop).

## Spare cases

### 11. zh-ar, ID 966: Step 1 (check the source): “collar” becomes a necklace

| | |
| --- | --- |
| Source | *(check in data/test/flores_cache)* |
| English (pivot) | Women must wear a collar when visiting a monastery, the collar must cover the knees and the shoulders. |
| Pivot output | يجب على المرأة ارتداء قلادة عند زيارة الدير، يجب أن تغطي القلادة الركبتين والكتفين. |
| Direct output | يجب على المرأة عند زيارة الرهبان ارتداء ملابس ملابس ملابس ملابس ملابس ملابس ملابس ملابس ملابس ملابس ملابس ملابس ملابس ملابس ملابس ملابس ملابس ملابس ملابس ملابس ملابس ملابس ملابس ملابس ملابس ملابس ملابس ملابس ملابس ملابس ملابس ملابس ملابس ملابس ملابس ملابس ملابس ملابس ملابس ملابس ملابس ملابس ملابس مل… |
| Reference | *(check in data/test/flores_cache)* |

The English says women must wear a “collar” that covers the knees and shoulders, and step 2 turns it into قلادة (a necklace). Check the Chinese source: if it means a skirt or covering garment, the error starts in step 1 and is passed on. Direct loops (ملابس ملابس ...).

### 12. zh-ar, ID 384: Counterexample: the pivot avoids a loop

| | |
| --- | --- |
| Source | *(check in data/test/flores_cache)* |
| English (pivot) | It attacks anything that enters the water; even giant dinosaurs such as the dragon are not its opponents. |
| Pivot output | يهاجم أي شيء يدخل الماء، حتى الديناصورات العملاقة مثل التنين ليست خصومها. |
| Direct output | يهاجم أي شيء يدخل المياه؛ وحتى الديناصورات الضخمة مثل الديناصورونغونغونغونغونغونغونغونغونغونغونغونغونغونغونغونغونغونغونغونغونغونغونغونغونغونغونغونغونغونغونغونغونغونغونغونغونغونغونغونغونغونغونغونغونغونغونغونغونغونغونغونغونغونغونغونغونغونغونغونغونغونغونغونغونغونغونغونغونغونغونغونغونغونغونغونغونغونغونغ… |
| Reference | *(check in data/test/flores_cache)* |

The pivot output is fluent; direct starts repeating a syllable (الديناصورونغونغونغ...). Not every pivot comparison favours direct, and the slides should say so.

## Limits of the automatic flags

`src/trace_pivot.py` only finds candidates. Some flags are false alarms: “1960s” written as 20世纪60年代 is
correct but counts as a lost number, and “4” written as “four” in the English counts as a step-1 number loss.
Meaning errors such as a wrong word sense (cases 6 and 7) are not flagged as step 1 by the script; we found them
by reading the source and the English side by side.
