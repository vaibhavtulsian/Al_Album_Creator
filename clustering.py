import numpy as np
from sklearn.cluster import DBSCAN, KMeans

def cluster_embeddings_dbscan(embeddings, eps=0.5, min_samples=2):
    """
    Groups embeddings using DBSCAN. Useful for finding dense groups of similar photos.
    """
    if len(embeddings) == 0:
        return []
    
    clustering = DBSCAN(eps=eps, min_samples=min_samples, metric='euclidean')
    labels = clustering.fit_predict(embeddings)
    return labels

def cluster_embeddings_kmeans(embeddings, n_clusters=10):
    """
    Groups embeddings using KMeans into a fixed number of clusters.
    """
    if len(embeddings) == 0:
        return []
    
    n_clusters = min(n_clusters, len(embeddings))
    clustering = KMeans(n_clusters=n_clusters, random_state=42, n_init='auto')
    labels = clustering.fit_predict(embeddings)
    return labels
