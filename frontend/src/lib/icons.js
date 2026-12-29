// The icons the site uses (Lucide), by the name each has here. Imported one by one, so that only
// these end up in the bundle.
import {
  ALargeSmall, ArrowDown, ArrowLeft, ArrowRight, ArrowUp, ArrowUpDown, Bold, BookOpen, Check, ChevronDown,
  ChevronLeft, ChevronRight, CircleUserRound, Clock, Ellipsis, ExternalLink, FileText, Image, Info, Italic, Languages, Link,
  List, ListFilter, ListIndentDecrease, ListIndentIncrease, ListOrdered, ListTree, Lock, Menu, Merge,
  MessageCircle, Pencil, Plus, Quote, Search, Settings, Shuffle, SlidersHorizontal, SmilePlus, Split, Subscript,
  Superscript, Table, Tag, Trash2, TriangleAlert, WandSparkles, X,
} from '@lucide/vue'

export const icons = {
  Add: Plus, ArrowDown, ArrowLeft, ArrowRight, ArrowUp, ArrowsVertical: ArrowUpDown, Book: BookOpen, Chat: MessageCircle,
  Checkmark: Check, ChevronDown, ChevronLeft, ChevronRight, Close: X, Document: FileText, Edit: Pencil, Filter: ListFilter,
  Image, Information: Info, IndentLess: ListIndentDecrease, IndentMore: ListIndentIncrease, Language: Languages, Launch: ExternalLink,
  FaceAdd: SmilePlus, Link, ListBulleted: List, ListNumbered: ListOrdered, Lock, MagicWand: WandSparkles, Menu, Merge,
  OverflowMenu: Ellipsis, Quotes: Quote, Search, Settings, SettingsAdjust: SlidersHorizontal, Shuffle, Split,
  Table, Tag, TextBold: Bold, TextFont: ALargeSmall, TextItalic: Italic, TextSubscript: Subscript,
  TextSuperscript: Superscript, Time: Clock, TrashCan: Trash2, Tree: ListTree, UserAvatar: CircleUserRound,
  WarningAlt: TriangleAlert,
}
