tasks=[('count','Count from 1 to 20 in order, separated by commas.',','.join(map(str,range(1,21)))),
       ('python','What does this Python expression return? Reply only with the list: [x*x for x in range(12) if x%3==1]','[1,16,49,100]'),
       ('math','A library has 7 shelves with 18 books each. 29 books are borrowed and 15 are returned. How many books remain? Reply only with the number.','112'),
       ('recall','The blue parcel has tracking code KX-73921.\n'+' Warehouse item: ordinary parcel awaiting shipment.\n'*256+'What is the tracking code for the blue parcel? Reply only with the code.','KX-73921')]
tasks.append(('warm',*tasks[-1][1:]))
