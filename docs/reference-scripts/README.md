# Reference scripts

Verbatim copies of the owner's `.bat` scripts that ap-app mirrors. They are not edited.

Quoting note: the scripts write the exclude pattern as `'\.keep'` (with single quotes).
cmd passes those quotes through to the tool. ap-app starts the tools without a shell,
so it passes the unquoted pattern `\.keep`.
