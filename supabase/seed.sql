-- Preloaded searches. Copied to every new account by the handle_new_user trigger
-- (and by scripts/add_user.py). Size blank = any size, which suits a reseller.
insert into public.search_templates (label, brand, keywords, exclude_keywords, size, category, max_price, min_profit) values
  ('Polo RL cable knits',      'Ralph Lauren', 'cable knit sweater',   'kids, boys, girls, toddler', '', 'tops',      30, 15),
  ('Carhartt Detroit & chore', 'Carhartt',     'jacket',               'kids, toddler, wip hoodie',   '', 'outerwear', 60, 20),
  ('Patagonia fleece',         'Patagonia',    'fleece',               'kids, toddler, baby',         '', 'outerwear', 45, 15),
  ('Arc''teryx shells',        'Arc''teryx',   'jacket',               'kids, replica',               '', 'outerwear', 120, 40),
  ('Levi''s vintage 501s',     'Levi''s',      'vintage 501',          'kids, 511, 505 premium',      '', 'bottoms',   30, 15),
  ('Vintage Nike',             'Nike',         'vintage 90s',          'kids, dunk, jordan',          '', 'tops',      25, 12),
  ('Stone Island jackets',     'Stone Island', 'jacket',               'badge only, patch only, kids','', 'outerwear', 90, 40),
  ('Stüssy tees & knits',      'Stussy',       '',                     'kids, sticker',               '', 'tops',      30, 12),
  ('Barbour wax jackets',      'Barbour',      'wax jacket',           'kids, liner only',            '', 'outerwear', 80, 30),
  ('Burberry trench',          'Burberry',     'trench coat',          'kids, scarf',                 '', 'outerwear', 120, 50)
on conflict (label) do nothing;
