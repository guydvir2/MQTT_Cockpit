class Config:
    def __init__(self, host, port, username, password, topics):
        self.host = host
        self.port = port
        self.username = username
        self.password = password
        self.topics = topics  # list of topic strings
