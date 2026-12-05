
import random

PRINCIPAL_COMMENTS = {
    'A': [
        "{name} has demonstrated exceptional academic excellence this term. Keep soaring!",
        "Outstanding achievement by {name}. A wonderful example to others.",
        "{name}'s dedication and hard work have produced excellent results. Well done!",
        "An impressive performance from {name}. Keep up the excellent work!",
        "{name} continues to distinguish themself through outstanding academic performance.",
        "Excellent results! {name} has shown remarkable commitment to learning.",
        "{name} has maintained a very high academic standard. Keep aiming higher!",
        "A brilliant term for {name}. The effort and determination are commendable.",
        "{name} has displayed remarkable academic ability and deserves special commendation.",
        "Exceptional performance by {name}. Continue to maintain this high standard.",
        "{name} is a highly dedicated student whose results reflect consistent hard work.",
        "A truly impressive achievement by {name}. Keep reaching for greater heights!"
    ],
    'B': [
        "{name} performed very well this term. Keep working towards excellence.",
        "A commendable performance by {name}. Greater achievements are within reach.",
        "{name}'s effort is appreciated. Continue working hard and aiming higher.",
        "A good academic performance from {name}. Maintain this positive attitude.",
        "{name} has made encouraging progress. More consistency could produce excellent results.",
        "Well done, {name}. Continue to develop your strengths and improve further.",
        "{name} has demonstrated good academic ability and commitment to learning.",
        "A very good term for {name}. Keep striving for outstanding achievement.",
        "{name} is progressing well academically. Greater dedication will bring even better results.",
        "Good performance by {name}. Continue to approach studies with determination.",
        "{name} has shown commendable improvement and should sustain the effort.",
        "A pleasing result from {name}. Keep up the hard work and aim for an A."
    ],
    'C': [
        "{name} has had a fair term. Consistent effort will bring better results.",
        "{name} is making progress, but greater dedication is needed.",
        "A satisfactory performance by {name}. More attention to weaker subjects is encouraged.",
        "{name} has shown potential. Regular study will help unlock it.",
        "There is room for improvement, and {name} should remain focused.",
        "{name} should develop a more consistent reading habit to improve performance.",
        "A reasonable effort from {name}. Greater concentration will produce better results.",
        "{name} is capable of achieving more with increased determination.",
        "Encourage {name} to participate actively and practise more frequently.",
        "{name} should take revision seriously and seek help where necessary.",
        "A fair achievement by {name}. Greater commitment is needed next term.",
        "{name} has the ability to improve significantly through consistent hard work."
    ],
    'D': [
        "{name} needs to put in greater effort to meet academic expectations.",
        "Performance is below the desired standard. More attention and support are needed for {name}.",
        "{name} requires closer academic supervision and regular practice.",
        "Additional lessons and consistent revision would help {name} improve.",
        "{name} should take studies more seriously and work harder next term.",
        "Greater commitment and a better study routine are necessary for {name}.",
        "{name} has room for improvement and should make better use of learning opportunities.",
        "Parents and teachers should encourage {name} to develop stronger study habits.",
        "{name} must demonstrate greater seriousness and consistency in academic work.",
        "A more determined approach to learning will help {name} achieve better results.",
        "{name} should identify difficult subjects and seek assistance without delay.",
        "Improvement is possible if {name} receives support and applies greater effort."
    ],
    'F': [
        "{name}'s performance is unsatisfactory. Immediate academic support is necessary.",
        "This result requires serious attention. {name} needs a stronger commitment to learning.",
        "{name} must work harder, revise regularly and seek help when necessary.",
        "This is a challenging result, but improvement is possible with determination and support.",
        "{name} needs urgent academic intervention and closer supervision.",
        "Parents and teachers should work together to support {name}'s academic improvement.",
        "{name} must develop better study habits and take classroom activities seriously.",
        "Significant improvement is required. {name} should make better use of extra lessons.",
        "{name} should not be discouraged but must make a determined effort to improve.",
        "A more serious attitude towards learning is urgently needed from {name}.",
        "{name} requires additional guidance, regular practice and consistent encouragement.",
        "Immediate attention is needed to help {name} overcome present academic difficulties."
    ],
}


TEACHER_COMMENTS = {
    'A': [
        "{name} participates actively and demonstrates excellent understanding of lessons.",
        "Excellent comprehension and outstanding classroom performance from {name}.",
        "{name} consistently produces high-quality academic work.",
        "{name} is a pleasure to teach and consistently demonstrates excellence.",
        "{name} shows impressive mastery of the topics taught.",
        "A highly attentive and hardworking student. Excellent work, {name}!",
        "{name} demonstrates initiative, confidence and outstanding learning ability.",
        "Excellent participation and remarkable understanding of classroom activities.",
        "{name} completes assignments diligently and performs exceptionally well.",
        "A disciplined and enthusiastic learner who consistently excels in class.",
        "{name} displays strong analytical skills and a commendable attitude towards learning.",
        "An outstanding classroom performance. {name} should maintain this standard."
    ],
    'B': [
        "{name} is hardworking and performs well during lessons.",
        "{name} remains focused and responds positively to instruction.",
        "A good term for {name}. Greater effort could lead to excellent results.",
        "{name} contributes positively to classroom activities and assessments.",
        "{name} shows strong academic potential and a willingness to learn.",
        "Good participation and a commendable attitude towards schoolwork.",
        "{name} understands most topics and should continue practising regularly.",
        "A promising performance from {name}. More consistency is encouraged.",
        "{name} completes most assignments satisfactorily and participates well.",
        "A dedicated learner who is making good academic progress.",
        "{name} demonstrates good understanding and should continue aiming higher.",
        "With sustained concentration and effort, {name} can achieve even more."
    ],
    'C': [
        "{name} is doing fairly well but needs to study more regularly.",
        "{name} participates in lessons but should improve revision habits.",
        "{name} has potential. Greater concentration in class will be helpful.",
        "{name} should complete more practice exercises to improve performance.",
        "{name} needs to strengthen understanding of some topics.",
        "More active participation will help {name} gain greater confidence.",
        "{name} should pay closer attention during lessons and ask questions when necessary.",
        "Regular revision and timely completion of assignments will improve {name}'s performance.",
        "{name} is capable of better results with more consistent effort.",
        "Encourage {name} to practise challenging topics more frequently.",
        "{name} should improve concentration and develop a stronger reading routine.",
        "A fair effort from {name}. Greater commitment to classwork is encouraged."
    ],
    'D': [
        "{name} needs consistent effort and closer supervision in studies.",
        "Extra coaching and regular revision would greatly benefit {name}.",
        "{name} must prioritise learning and complete more practice exercises.",
        "{name} should attend extra lessons and participate more actively.",
        "{name} needs targeted academic support from teachers and parents.",
        "Greater concentration and seriousness are required during lessons.",
        "{name} should complete assignments regularly and seek help with difficult topics.",
        "A more disciplined approach to schoolwork will help {name} improve.",
        "{name} needs to revise daily and take classroom activities more seriously.",
        "More active participation and consistent practice are strongly encouraged.",
        "{name} should improve punctuality in completing assignments and class exercises.",
        "With proper guidance and greater effort, {name} can make encouraging progress."
    ],
    'F': [
        "{name} requires urgent mentoring and additional remedial lessons.",
        "{name} must take academic work seriously and seek assistance regularly.",
        "{name} is experiencing academic difficulties and needs immediate attention.",
        "Extra practice, guidance and supervision are essential for {name}.",
        "{name} must make a determined effort to improve academic performance.",
        "Greater attention during lessons and regular revision are urgently required.",
        "{name} should not hesitate to ask teachers for help with difficult topics.",
        "A more committed attitude towards learning is necessary for {name}.",
        "{name} needs a structured study routine and close academic guidance.",
        "Parents and teachers should work together to help {name} improve.",
        "{name} must complete assignments, attend extra lessons and practise consistently.",
        "With serious commitment and the right support, {name} can make progress."
    ],
}
