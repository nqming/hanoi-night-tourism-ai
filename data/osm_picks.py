"""OpenStreetMap places chosen by hand, with a description and the values OSM does not hold.

The crawler fetches name, position, street and opening hours by id. `hours` is only used when OSM has
none; such hours and every price are estimates (the app marks them with "~"), except where a comment
names a source. Performances depend on the programme, so their descriptions say to check it first.
"""

from __future__ import annotations

from typing import Any, Dict

PARK = {"category": "scenic_view", "hours": (5.0, 23.0), "cost": 0, "duration": 45, "indoor": False}
SQUARE = {"category": "scenic_view", "hours": (0.0, 24.0), "cost": 0, "duration": 25, "indoor": False}
MUSEUM = {"category": "daytime_heritage", "hours": (8.0, 17.0), "cost": 40_000, "duration": 80, "indoor": True}
SHRINE = {"category": "daytime_heritage", "hours": (8.0, 17.0), "cost": 0, "duration": 35, "indoor": False}
STAGE = {"category": "culture_art", "hours": (19.0, 22.0), "cost": 200_000, "duration": 100, "indoor": True}
CINEMA = {"category": "culture_art", "hours": (9.0, 23.5), "cost": 100_000, "duration": 120, "indoor": True}
GALLERY = {"category": "culture_art", "hours": (9.0, 18.0), "cost": 0, "duration": 45, "indoor": True}
AQUARIUM = {"category": "culture_art", "hours": (10.0, 20.0), "cost": 250_000, "duration": 100, "indoor": True}
MALL = {"category": "walking_market", "hours": (10.0, 22.0), "cost": 100_000, "duration": 75, "indoor": True}
NIGHT_MARKET = {"category": "walking_market", "cost": 80_000, "duration": 60, "indoor": False}

_CHECK_VI = " Lịch diễn thay đổi theo chương trình, nên xem lịch và đặt vé trước."
_CHECK_EN = " The programme changes, so check the schedule and book ahead."


def _p(kind: Dict[str, Any], vi: str, en: str, **values: Any) -> Dict[str, Any]:
    return {**kind, **values, "vi": vi, "en": en}


OSM_PICKS: Dict[str, Dict[str, Any]] = {
    # --- Museums and monuments (daytime) ---
    # Price: mekongasean.vn, 11/04/2025
    "way/1148571536": _p(MUSEUM, "Bảo tàng lớn ở phía tây thành phố với xe tăng, máy bay và hiện vật lịch sử quân sự, có tháp Chiến Thắng cao 45 m trước sân.", "Large museum in the west of the city with tanks, aircraft and military history exhibits, and a 45 m Victory Tower in front.", duration=120),
    "way/37933256": _p(MUSEUM, "Bảo tàng trong tòa nhà kiến trúc Đông Dương ở phố Tràng Tiền, trưng bày lịch sử Việt Nam từ thời tiền sử.", "Museum in an Indochinese-style building on Trang Tien Street, covering Vietnamese history from prehistory on."),
    "way/37629143": _p(MUSEUM, "Bảo tàng về cuộc đời Chủ tịch Hồ Chí Minh, nằm cạnh Lăng Bác và Chùa Một Cột.", "Museum about the life of President Ho Chi Minh, next to the Mausoleum and the One Pillar Pagoda."),
    "way/704147278": _p(MUSEUM, "Bảo tàng về phụ nữ Việt Nam trong gia đình, lịch sử và trang phục các dân tộc, ở phố Lý Thường Kiệt.", "Museum about Vietnamese women in family life, history and ethnic dress, on Ly Thuong Kiet Street."),
    # Price: thoibaotaichinhvietnam.vn, 11/12/2024
    "way/208255133": _p(MUSEUM, "Bảo tàng về Thăng Long - Hà Nội trong tòa nhà hình kim tự tháp ngược gần Trung tâm Hội nghị Quốc gia.", "Museum of Thang Long - Hanoi in an inverted-pyramid building near the National Convention Center.", cost=30_000),
    "way/1219524639": _p(MUSEUM, "Bảo tàng trưng bày máy bay, tên lửa và rađa của lực lượng Phòng không - Không quân ở đường Trường Chinh.", "Aircraft, missiles and radar of the Air Defence - Air Force, on Truong Chinh Street."),
    "way/1019050231": _p(MUSEUM, "Bảo tàng về 12 ngày đêm cuối năm 1972, có xác máy bay B52 và khí tài phòng không ngoài sân.", "Museum about the twelve days and nights of December 1972, with B-52 wreckage and air-defence weapons in the yard.", cost=0, duration=60),
    "way/1519545462": _p(MUSEUM, "Ngôi nhà ở phố Hàm Long, nơi thành lập chi bộ Cộng sản đầu tiên ở Việt Nam năm 1929.", "House on Ham Long Street where the first Communist cell in Vietnam was founded in 1929.", cost=0, duration=30),
    "way/776437155": _p(SHRINE, "Di tích tòa thành cổ hình xoáy ốc gắn với An Dương Vương và truyền thuyết nỏ thần, ở Đông Anh.", "Ancient spiral citadel linked to King An Duong Vuong and the legend of the magic crossbow, in Dong Anh.", cost=30_000, duration=100),
    "way/37625751": _p(SHRINE, "Nơi viếng Chủ tịch Hồ Chí Minh trên Quảng trường Ba Đình, chỉ mở buổi sáng và yêu cầu trang phục lịch sự.", "Resting place of President Ho Chi Minh on Ba Dinh Square, open in the morning only; modest dress required.", duration=45),
    "way/697326496": _p(SHRINE, "Ngôi chùa nhỏ dựng trên một cột đá giữa hồ, biểu tượng quen thuộc của Hà Nội.", "Small pagoda on a single stone pillar in a pond, a well-known symbol of Hanoi.", duration=25),
    "relation/21404732": _p(SHRINE, "Khu di tích có nhà sàn Bác Hồ, ao cá và vườn cây sau Phủ Chủ tịch.", "Grounds with Ho Chi Minh's stilt house, the fish pond and gardens behind the Presidential Palace.", cost=40_000, duration=60),
    "way/207178319": _p(PARK, "Vườn cây lâu năm rợp bóng ở Ba Đình, hợp đi dạo và cho trẻ em chơi.", "Shady garden of old trees in Ba Dinh, good for a stroll and for children.", hours=(6.0, 21.0), cost=5_000),
    "way/28945667": _p(PARK, "Vườn thú của thành phố bên hồ Thủ Lệ, hợp gia đình có trẻ nhỏ.", "The city zoo beside Thu Le Lake, suited to families with young children.", category="daytime_heritage", cost=50_000, duration=100),
    # --- Temples, pagodas, churches (daytime) ---
    "way/1582495045": _p(SHRINE, "Ngôi chùa ở Cầu Giấy được nhiều bạn trẻ đến cầu duyên.", "Pagoda in Cau Giay where many young people come to pray for love."),
    "way/704134588": _p(SHRINE, "Ngôi chùa lớn giữa trung tâm, trụ sở Giáo hội Phật giáo Việt Nam.", "Large pagoda in the city centre, seat of the Vietnam Buddhist Sangha."),
    "way/175975025": _p(SHRINE, "Ngôi chùa cổ thờ thiền sư Từ Đạo Hạnh, có sân gạch và cây cổ thụ yên tĩnh.", "Old pagoda dedicated to the monk Tu Dao Hanh, with quiet brick courtyards and old trees."),
    "way/1140667038": _p(SHRINE, "Ngôi chùa gần Ngã Tư Sở, rất đông người đến lễ cầu an đầu năm.", "Pagoda near Nga Tu So, very busy with prayers for peace at the start of the year."),
    "way/840803791": _p(SHRINE, "Ngôi chùa cổ trong ngõ phố Bạch Mai, nổi bật với tháp Diệu Quang nhiều tầng.", "Old pagoda in an alley off Bach Mai Street, known for its many-tiered Dieu Quang tower."),
    "way/941901613": _p(SHRINE, "Nơi thờ Mẫu Liễu Hạnh trên bán đảo nhô ra Hồ Tây, đông khách ngày rằm và mồng một.", "Shrine to the Mother Goddess Lieu Hanh on a peninsula in West Lake, crowded on the 1st and 15th lunar days."),
    "way/207178320": _p(SHRINE, "Đền thờ Huyền Thiên Trấn Vũ, có tượng đồng đen lớn, là một trong Thăng Long tứ trấn.", "Temple to Tran Vu with a large black bronze statue, one of the four guardian temples of Thang Long.", cost=10_000),
    "way/700840711": _p(SHRINE, "Ngôi đền cổ ở phố Hàng Buồm, trấn phía đông trong Thăng Long tứ trấn.", "Old temple on Hang Buom Street, the eastern one of the four guardian temples of Thang Long."),
    "way/1481550721": _p(SHRINE, "Đền thờ Linh Lang bên hồ Thủ Lệ, trấn phía tây trong Thăng Long tứ trấn.", "Temple to Linh Lang beside Thu Le Lake, the western one of the four guardian temples of Thang Long."),
    "relation/19179452": _p(SHRINE, "Đền thờ Hai Bà Trưng ở phố Đồng Nhân, có hội đền vào tháng hai âm lịch.", "Temple to the Trung Sisters on Dong Nhan Street, with a festival in the second lunar month."),
    "way/947089943": _p(SHRINE, "Đền thờ Cao Sơn Đại Vương, trấn phía nam trong Thăng Long tứ trấn.", "Temple to Cao Son, the southern one of the four guardian temples of Thang Long."),
    "way/1390007833": _p(SHRINE, "Ngôi đình cổ bên sông Hồng thờ Lý Ông Trọng, di tích quốc gia đặc biệt.", "Old communal house by the Red River dedicated to Ly Ong Trong, a special national monument."),
    "way/1217390576": _p(SHRINE, "Đạo quán cổ ở phố Cát Linh gắn với chuyện tình Tú Uyên - Giáng Kiều.", "Old Taoist temple on Cat Linh Street linked to the love story of Tu Uyen and Giang Kieu."),
    "way/698018249": _p(SHRINE, "Nhà thờ Công giáo kết hợp kiến trúc Âu - Á, xây thời Pháp ở phố Phan Đình Phùng.", "Catholic church mixing European and Asian architecture, built in the French period on Phan Dinh Phung Street."),
    "way/944513319": _p(SHRINE, "Nhà thờ Công giáo kiến trúc Gothic trên phố Hàm Long.", "Gothic-style Catholic church on Ham Long Street."),
    "way/700620997": _p(SHRINE, "Thánh đường Hồi giáo duy nhất ở Hà Nội, trên phố Hàng Lược.", "The only mosque in Hanoi, on Hang Luoc Street."),
    # --- Evening sights in the open air ---
    "way/700627452": _p(SQUARE, "Cửa ô duy nhất còn lại của kinh thành Thăng Long, đi qua ngắm được cả buổi tối.", "The last remaining old gate of Thang Long, which you can walk through in the evening too.", category="heritage_night"),
    "way/185531691": _p(SQUARE, "Cổng phía bắc của thành Hà Nội trên phố Phan Đình Phùng, còn dấu đạn đại bác năm 1882.", "Northern gate of the Hanoi citadel on Phan Dinh Phung Street, still showing cannon marks from 1882.", category="heritage_night"),
    "way/242518340": _p(SQUARE, "Tháp nước bằng đá xây cuối thế kỷ 19 ở nút giao Hàng Đậu, ngắm từ ngoài phố.", "Stone water tower from the late 19th century at the Hang Dau junction, seen from the street.", category="heritage_night"),
    "node/11680905925": _p(SQUARE, "Quảng trường có đài phun nước ở đầu phố cổ, ngay bờ bắc Hồ Hoàn Kiếm.", "Square with a fountain at the edge of the Old Quarter, on the north shore of Hoan Kiem Lake."),
    "node/6611717983": _p(SQUARE, "Quảng trường trước Nhà hát Lớn, đẹp khi lên đèn buổi tối.", "Square in front of the Opera House, attractive when lit up in the evening."),
    "way/879841441": _p(PARK, "Vườn hoa có đài phun nước Con Cóc thời Pháp, giữa khu nhà cổ phố Ngô Quyền.", "Garden with the French-era Toad Fountain, among old buildings on Ngo Quyen Street.", duration=25),
    "way/1582902282": _p(PARK, "Vườn hoa nhiều cây xanh ở đầu phố Quán Thánh, thường gọi là vườn hoa Hàng Đậu.", "Leafy garden at the start of Quan Thanh Street, usually called Hang Dau garden.", duration=25),
    "way/1582902092": _p(PARK, "Công viên trước Cột cờ Hà Nội, nhiều người ra trượt patin và đi dạo buổi tối.", "Park opposite the Hanoi Flag Tower, popular for skating and walking in the evening.", duration=30),
    "way/38137267": _p(PARK, "Công viên quanh hồ Thành Công, có đường dạo ven nước.", "Park around Thanh Cong Lake with a waterside path."),
    "way/570596478": _p(PARK, "Hồ nhỏ có vườn hoa và lối đi dạo giữa khu Giảng Võ.", "Small lake with a garden and walking path in the Giang Vo area.", duration=30),
    "way/29133247": _p(PARK, "Công viên trên gò gắn với chiến thắng của vua Quang Trung năm 1789, có tượng đài và cây cổ thụ.", "Park on the mound linked to King Quang Trung's victory of 1789, with a monument and old trees.", hours=(6.0, 21.0)),
    "way/1211556646": _p(PARK, "Công viên ven hồ Xã Đàn, chỗ đi bộ và hóng mát của người dân quanh vùng.", "Lakeside park where locals walk and cool off.", duration=30),
    "way/181575389": _p(PARK, "Công viên có hồ, đường chạy và sân chơi trẻ em giữa khu Cầu Giấy.", "Park with a lake, running path and playground in the middle of Cau Giay."),
    "way/208197731": _p(PARK, "Công viên có hồ và nhiều cây xanh gần Bảo tàng Dân tộc học.", "Leafy park with a lake near the Museum of Ethnology."),
    "way/208188482": _p(PARK, "Công viên rộng ở phía bắc thành phố với hồ nước và tượng đài Hòa Bình.", "Wide park in the north of the city with a lake and the Peace monument."),
    "way/497037748": _p(PARK, "Công viên có hồ điều hòa và đường dạo ở khu Thanh Xuân.", "Park with a lake and walking paths in Thanh Xuan."),
    "way/661165879": _p(PARK, "Công viên quanh hồ Phùng Khoang bên đường Tố Hữu.", "Park around Phung Khoang Lake on To Huu Street."),
    "way/770328959": _p(PARK, "Công viên ở Hà Đông lấy chủ đề bầu trời, có hồ nước và mô hình các hành tinh.", "Sky-themed park in Ha Dong with a lake and models of the planets.", duration=60),
    "way/250707924": _p(PARK, "Hồ ở khu đô thị Văn Quán, quanh hồ có nhiều hàng ăn và cà phê buổi tối.", "Lake in the Van Quan neighbourhood, lined with places to eat and cafés in the evening."),
    "relation/12290505": _p(PARK, "Hồ lớn ở phía nam thành phố, hợp hóng gió và uống cà phê ven hồ.", "Large lake in the south of the city, good for a breeze and a lakeside coffee."),
    "way/702651470": _p(PARK, "Công viên rất rộng ở phía nam với hồ, bãi cỏ cắm trại và đường đạp xe.", "Very large park in the south with lakes, picnic lawns and cycling paths.", hours=(6.0, 21.0), duration=90),
    "way/908417669": _p(PARK, "Công viên có hồ và khoảng xanh rộng ở phía đông sông Hồng.", "Park with a lake and wide green space east of the Red River."),
    "way/136176176": _p(PARK, "Công viên quanh hồ Đền Lừ, chỗ đi bộ buổi tối của khu Tương Mai.", "Park around Den Lu Lake, an evening walking spot in Tuong Mai.", duration=30),
    "way/11857613": _p(PARK, "Hồ rộng ở khu Định Công với đường dạo quanh bờ.", "Wide lake in Dinh Cong with a path around the shore.", duration=30),
    # --- Pedestrian streets and markets ---
    # Weekend hours: vietnamairlines.com travel guide to the walking streets (2025)
    "way/11837692": _p(NIGHT_MARKET, "Không gian đi bộ quanh hồ Ngọc Khánh vào tối cuối tuần, có hàng ăn và biểu diễn đường phố.", "Walking space around Ngoc Khanh Lake on weekend evenings, with food stalls and street performances.", name="Phố đi bộ hồ Ngọc Khánh", name_en="Ngoc Khanh Lake Walking Street", hours=(18.0, 22.0), cost=50_000),
    # Hours of the next four: mia.vn (21/11/2025) and vietnamairlines.com
    "node/13916784573": _p(NIGHT_MARKET, "Chợ đêm bình dân ở phía nam với đồ ăn vặt, quần áo và đồ thủ công.", "Everyday night market in the south with snacks, clothes and handicrafts.", hours=(18.0, 25.0)),
    "node/2471647464": _p(NIGHT_MARKET, "Khu chợ quần áo, giày dép giá sinh viên, đông nhất vào buổi tối, có nhiều đồ ăn vặt.", "Student-priced clothes and shoe market, busiest in the evening, with plenty of snacks.", name="Chợ đêm Phùng Khoang", name_en="Phung Khoang Night Market", hours=(17.5, 22.5)),
    "way/1116246887": _p(NIGHT_MARKET, "Chợ thời trang và đồ ăn vặt của sinh viên quanh khu đại học Cầu Giấy.", "Fashion and snack market for students around the Cau Giay universities.", name="Chợ đêm Nhà Xanh", name_en="Nha Xanh Night Market", hours=(18.0, 22.5)),
    "way/930229621": _p(NIGHT_MARKET, "Chợ đầu mối hoa quả, thực phẩm họp suốt đêm dưới chân cầu Long Biên, nhộn nhịp nhất sau nửa đêm.", "Wholesale fruit and food market running all night at the foot of Long Bien Bridge, busiest after midnight.", hours=(22.0, 30.0), cost=30_000, duration=45),
    "way/1212230635": _p(NIGHT_MARKET, "Chợ lớn lâu đời của phố cổ, bán vải, quần áo, đồ khô và quà lưu niệm vào ban ngày.", "The Old Quarter's large, long-standing market, selling fabric, clothes, dried goods and souvenirs by day.", indoor=True),
    # --- Shopping centres: dry places for a rainy evening ---
    "way/840041412": _p(MALL, "Trung tâm thương mại lớn phía đông sông Hồng với khu ẩm thực, siêu thị Nhật và rạp phim.", "Large mall east of the Red River with a food court, Japanese supermarket and cinema."),
    "way/740919090": _p(MALL, "Trung tâm thương mại lớn ở Hà Đông với khu ẩm thực, siêu thị Nhật và khu vui chơi.", "Large mall in Ha Dong with a food court, Japanese supermarket and play areas."),
    "way/1192928626": _p(MALL, "Trung tâm thương mại lớn gần Hồ Tây với nhiều nhà hàng, rạp phim và thủy cung.", "Large mall near West Lake with many restaurants, a cinema and an aquarium."),
    "way/1582903212": _p(MALL, "Trung tâm mua sắm hàng hiệu trong tòa nhà kiểu Pháp nhìn ra Hồ Hoàn Kiếm.", "Luxury shopping centre in a French-style building facing Hoan Kiem Lake.", duration=45),
    "relation/11534793": _p(MALL, "Trung tâm thương mại ở phố Bà Triệu với nhiều nhà hàng và rạp phim.", "Mall on Ba Trieu Street with many restaurants and a cinema."),
    "node/11886200435": _p(MALL, "Trung tâm thương mại ở ngã tư Liễu Giai - Kim Mã với nhà hàng và cửa hàng thời trang.", "Mall at the Lieu Giai - Kim Ma crossing with restaurants and fashion shops."),
    "node/4171931890": _p(MALL, "Trung tâm thương mại ngầm rộng ở Thanh Xuân với khu ăn uống và vui chơi.", "Wide underground mall in Thanh Xuan with dining and play areas."),
    "node/11176709229": _p(MALL, "Trung tâm thương mại ở khu Times City với khu ăn uống, vui chơi và quảng trường nhạc nước bên ngoài.", "Mall in Times City with dining and play areas and a musical-fountain square outside."),
    "way/839663172": _p(MALL, "Trung tâm thương mại phía tây thành phố với khu ăn uống, rạp phim và khu vui chơi.", "Mall in the west of the city with dining, a cinema and play areas."),
    "relation/20656551": _p(MALL, "Trung tâm thương mại mới ở phố Nguyễn Thái Học với nhà hàng và rạp phim.", "New mall on Nguyen Thai Hoc Street with restaurants and a cinema."),
    # --- Stages, cinemas, exhibitions ---
    "way/1189686007": _p(STAGE, "Nhà hát hiện đại gần Hồ Hoàn Kiếm, diễn hòa nhạc, opera và ba lê." + _CHECK_VI, "Modern theatre near Hoan Kiem Lake for concerts, opera and ballet." + _CHECK_EN, cost=500_000, duration=120),
    "way/1233492875": _p(STAGE, "Nhà hát kịch, ca nhạc và chương trình thiếu nhi ở phố Ngô Thì Nhậm." + _CHECK_VI, "Theatre for drama, music and children's shows on Ngo Thi Nham Street." + _CHECK_EN),
    "way/1582903215": _p(STAGE, "Rạp diễn kịch nói ở phố Tràng Tiền, gần Nhà hát Lớn." + _CHECK_VI, "Drama theatre on Trang Tien Street, near the Opera House." + _CHECK_EN),
    "way/1088223327": _p(STAGE, "Nhà hát múa rối cạn và rối nước ở đường Trường Chinh, hợp gia đình." + _CHECK_VI, "Dry and water puppetry theatre on Truong Chinh Street, good for families." + _CHECK_EN, cost=100_000, duration=60),
    # Price: vietnamplus.vn, 100,000-200,000 VND
    "way/242518341": _p(STAGE, "Rạp xiếc cạnh Công viên Thống Nhất, diễn xiếc người và ảo thuật, hợp gia đình." + _CHECK_VI, "Circus next to Thong Nhat Park with acrobats and magic, good for families." + _CHECK_EN, cost=150_000),
    "way/1083788958": _p(STAGE, "Nhà hát ở phố Kim Mã, diễn chèo và nghệ thuật truyền thống." + _CHECK_VI, "Theatre on Kim Ma Street for cheo opera and traditional arts." + _CHECK_EN),
    "way/858790614": _p(STAGE, "Trung tâm biểu diễn ở phố Huỳnh Thúc Kháng với ca múa nhạc và kịch." + _CHECK_VI, "Performance centre on Huynh Thuc Khang Street for music, dance and drama." + _CHECK_EN),
    "way/700840688": _p(STAGE, "Rạp hát lâu đời giữa phố cổ, nơi diễn cải lương." + _CHECK_VI, "Long-standing theatre in the Old Quarter for cai luong opera." + _CHECK_EN),
    "way/136258265": _p(CINEMA, "Cụm rạp phim lớn ở phố Láng Hạ, vé mềm và đông bạn trẻ.", "Large cinema complex on Lang Ha Street with cheaper tickets and a young crowd.", cost=80_000),
    "way/1089076699": _p(CINEMA, "Rạp phim lâu đời ở phố Hàng Bài, gần Hồ Hoàn Kiếm.", "Long-standing cinema on Hang Bai Street, near Hoan Kiem Lake.", cost=80_000),
    "node/12589868469": _p(CINEMA, "Rạp phim giá mềm gần các trường đại học ở đường Xuân Thủy.", "Low-priced cinema near the universities on Xuan Thuy Street.", cost=70_000),
    "node/13806229565": _p(CINEMA, "Rạp phim trong trung tâm thương mại Hanoi Centre.", "Cinema inside the Hanoi Centre mall."),
    "node/11085187216": _p(AQUARIUM, "Thủy cung trong Lotte Mall gần Hồ Tây, hợp gia đình có trẻ nhỏ.", "Aquarium in Lotte Mall near West Lake, good for families with children."),
    # Hours and price (160,000-270,000 VND): vinwonders.com, 2026
    "way/1331638484": _p(AQUARIUM, "Thủy cung ở tầng hầm Vincom Times City với đường hầm kính và cá mập.", "Aquarium in the basement of Vincom Times City with a glass tunnel and sharks.", hours=(10.0, 22.0), cost=230_000),
    "way/1234036432": _p(GALLERY, "Phòng tranh ở phố Lý Đạo Thành, xem và mua tranh Việt Nam đương đại.", "Gallery on Ly Dao Thanh Street showing and selling contemporary Vietnamese painting.", duration=30),
    "way/1582903210": _p(GALLERY, "Nhà triển lãm ở phố Ngô Quyền, thường xuyên có triển lãm tranh và ảnh.", "Exhibition house on Ngo Quyen Street with regular painting and photography shows."),
}

# Places the filters let through although they should not be added
OSM_SKIP: Dict[str, str] = {
    "node/13655302602": "BINGXUE: chain",
    "node/11726901669": "Bún cá Hương Thủy: impossible hours",
    "node/2523425211": "Cà Phê Giang: branch of Cà phê Giảng",
    "node/14331471501": "Jrung hoa Janggunzip: branch of Janggunzip",
    "node/13617030701": "Katinat: chain",
    "node/14072358101": "Là Việt Vọng Đức: branch of Là Việt Coffee",
    "node/11301609147": "MasterChef: unclear name",
    "node/2536164568": "Minh's Jazz Club: the same club as Bình Minh Jazz Club",
    "node/7106536485": "Phổ Như Lự: unclear name",
    "way/1040806925": "Quán Nướng Abéo: entered twice",
    "way/1246805135": "Sumo BBQ: chain",
    "node/13838082336": "Trung Nguyên E-Coffee - Galaxy Tố Hữu: branch of a place already listed",
    "way/675842233": "Tạp Hóa Tuấn Nhung: a grocery",
    "node/10098130620": "Youone Hotdog: chain",
    "node/10098130621": "Youone Hotdog: chain",
    "node/10098130622": "Youone Hotdog: chain",
    "node/14344475341": "muy Biêng: unclear name",
}
