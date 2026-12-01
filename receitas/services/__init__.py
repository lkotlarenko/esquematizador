"""Adapters for the outside world: YouTube, Groq, Google Drive, captions, audio pieces.

Everything here runs on worker threads and raises ``ServiceError``/``AppError`` kinds that
the interface explains in plain Portuguese.
"""
