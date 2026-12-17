# A missing record raises NotFound

A lookup that finds no record raises `store.errors.NotFound`. The caller decides whether a missing record is an error, so a lookup never logs it or turns it into `None`.
