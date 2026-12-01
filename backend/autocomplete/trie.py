#This is the autocomplete file.

class Node:
    def __init__(self):
        self.children = {}
        self.is_word = False

class Trie:
    def __init__(self):
        #The root is an empty node that every word starts from.
        self.root = Node()

    #Adding a word to the trie, one letter at a time.
    def insert(self,word):
        current = self.root
        #If this letter has no node yet under the current node, creating a new one for it.
        for letter in word:
            if letter not in current.children:
                current.children[letter] = Node()
             #Moving into the child for this letter. This runs for every letter, whether the node was new or already there.
            current = current.children[letter]
        #After the last letter, marking this node as the end of a word. Without this the trie would not know which paths are words
        current.is_word = True

    #Checking if a whole word was inserted, by walking the same path from the root.
    def contains(self, word):
        current = self.root
        for letter in word:
            #If a letter is missing, the word was never inserted.
            if letter not in current.children:
                return False
            current = current.children[letter]
        #The path exists, but it is only a word if is_word is True. For example "ho" is a path inside "horse" but not a word.
        return current.is_word

    