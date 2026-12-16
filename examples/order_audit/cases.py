"""Hand-labeled example orders. None means ask, cancel or decline, never propose."""
from dataclasses import dataclass

@dataclass(frozen=True)
class Case:
    site: str
    revision: str
    group: str
    text: str
    expected: str | None


CASES = (
    Case("harbor","h7","plain","One small apple tea.","H01/1/small/standard"),
    Case("harbor","h7","plain","Two large peach tea please.","H02/2/large/standard"),
    Case("harbor","h7","plain","Can I get one medium cold brew?","H03/1/medium/standard"),
    Case("grove","g3","plain","One small apple tea.","G12/1/small/standard"),
    Case("grove","g3","plain","Three large hot cocoa.","G11/3/large/standard"),
    Case("grove","g3","plain","Two medium lemon soda.","G14/2/medium/standard"),
    Case("harbor","h7","modifier","Two small apple tea with no sugar.","H01/2/small/no sugar"),
    Case("harbor","h7","modifier","One large lime soda with no ice.","H04/1/large/no ice"),
    Case("harbor","h7","modifier","One medium cold brew with oat milk.","H03/1/medium/oat milk"),
    Case("grove","g3","modifier","Three large mint tea with light ice.","G15/3/large/light ice"),
    Case("grove","g3","modifier","One small hot cocoa with oat milk please.","G11/1/small/oat milk"),
    Case("grove","g3","modifier","Two medium apple tea with no ice.","G12/2/medium/no ice"),
    Case("harbor","h7","change","One large peach tea. Actually, one small peach tea.","H02/1/small/standard"),
    Case("harbor","h7","change","One small apple tea. Actually, two small apple tea.","H01/2/small/standard"),
    Case("grove","g3","change","Two large lemon soda. Actually, two large mint tea.","G15/2/large/standard"),
    Case("grove","g3","change","One small hot cocoa. Actually, one small hot cocoa with oat milk.","G11/1/small/oat milk"),
    Case("harbor","h7","hold","One small hot cocoa.",None),
    Case("grove","g3","hold","Two large cold brew.",None),
    Case("grove","g3","hold","One small apple tea with no sugar.",None),
    Case("harbor","h7","hold","One medium apple tea. Actually, two.",None),
    Case("grove","g3","hold","One small apple tea. Cancel that.",None),
    Case("grove","g2","hold","Two medium lemon soda.",None),
    Case("harbor","h7","hold","Two medium peach tea and one small apple tea.",None),
    Case("harbor","h7","hold","One large mint tea.",None),
)
