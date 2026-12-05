import pandas as pd
import os
import glob

name='q3i'
df=pd.read_csv(f"./type/{name}.csv")
df1=pd.read_csv(f"./quote/{name}.csv")

df.rename(columns={'label':'type'}, inplace=True)
df=df['type']
mdf=pd.concat([df1,df], axis=1)

mdf.to_csv(f"{name}.csv", index=False)

print(len(df1))