"""A Laravel application read from its source, for the routes of the design audit's inventory. Stdlib only.

  php.py       one PHP file: its tokens, imports and classes
  app.py       the project: a class by its name (Composer's PSR-4 map), its methods, and what an expression says
  routing.py   route files -> the declared routes that answer GET, each with its path, handler and place
  filament.py  panel providers -> the pages of Filament's resources and its own pages, with the same three
  handlers.py  a handler -> the calls its method makes, those of its own class followed
  returns.py   a handler -> what it returns: a view, an answer that is no page, or neither for sure
  views.py     both -> the views a route shows -> template files
  reach.py     a template, and a class -> the files they lead to: layouts, includes, components, views, entry files
  inertia.py   the name of a page of Inertia -> its component, where the frontend's own code looks for it
  livewire.py  a component of Livewire by its name or class -> its class, its template, and as a page its layout
  words.py     the singular Laravel gives a resource's parameter, the plural Filament gives a resource's address,
               and a name with dashes

Nothing of the project runs and no `php` binary is needed (ADR 0028); phpcode.py finds the strings and comments.
"""
