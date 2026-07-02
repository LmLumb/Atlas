content = open('callbacks/backtest.py', encoding='utf-8').read()
old = "all_days = pd.date_range(start=price_df.index.min(), end=price_df.index.max(), freq='D')"
new = "all_days = pd.date_range(start=price_df.index.min(), end=price_df.index.max(), freq='B')"
count = content.count(old)
content2 = content.replace(old, new)
open('callbacks/backtest.py', 'w', encoding='utf-8').write(content2)
print(f'Replaced {count} occurrences of freq=D with freq=B')
