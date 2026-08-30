# DPN Aqua Labs POS v2.21.7

Critical desktop interaction hotfix. Fixes a PySide6 QLayoutItem runtime crash in the shared responsive-dialog helper that prevented Cash Office dialogs such as Add/Remove Safe Cash and Close & Reconcile from opening. The helper now moves widgets/layouts without calling the unsupported QLayoutItem.stretch() API. Windows fixed-file version metadata is synchronized to 2.21.7.0. Android remains Mobile 1.8.3 because this defect is desktop Qt-only.
