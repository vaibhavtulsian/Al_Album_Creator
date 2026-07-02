import pickle
with open("cache.pkl", "rb") as f:
    data = pickle.load(f)
    print(data[0]['metadata'].keys())
