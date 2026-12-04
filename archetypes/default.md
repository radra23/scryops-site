+++
date = '{{ .Date }}'
lastmod = '{{ .Date }}'
draft = true
# update_note = ''  # optional, inline Markdown. When you revise: bump lastmod and fill this in.
title = '{{ replace .File.ContentBaseName "-" " " | title }}'
+++
