#This is the autocomplete file.

class Node:
    def __init__(self):
        self.children = {}
        self.is_word = False
        self.count = 0
        #Creating a list that will hold top 5 word-count pairs.
        self.top = []

class Trie:
    def __init__(self):
        #The root is an empty node that every word starts from.
        self.root = Node()

    #Adding a word to the trie, one letter at a time.
    def insert(self,word,count = 0):
        current = self.root
        #If this letter has no node yet under the current node, creating a new one for it.
        for letter in word:
            if letter not in current.children:
                current.children[letter] = Node()
             #Moving into the child for this letter. This runs for every letter, whether the node was new or already there.
            current = current.children[letter]
        #After the last letter, marking this node as the end of a word. Without this the trie would not know which paths are words
        current.is_word = True
        current.count = count

    #Walking down the trie along the letters of a prefix and returning the node where the prefix ends.
    #If a letter has no node, the prefix does not exist in the trie, so it returns None.
    def find_node(self,prefix):
            current = self.root
            for letter in prefix:
                if letter not in current.children:
                    return None
                #Moving into the child for this letter
                #So the next letter is checked against that node's children.
                current = current.children[letter]
            return current

    #Checking if a whole word was inserted, by walking the same path from the root.
    def contains(self, word):
        node = self.find_node(word)
        #No node means the path does not exist, so the word was never inserted.
        if node is None:
            return False
        #The path exists, but it is only a word if is_word is True. For example "ho" is a path inside "horse" but not a word.
        return node.is_word

    #Helper that collects every word below a node. 
    #It calls itself on each child, adding one letter each time.
    #letters_so_far is the word spelled by the path to this node, and results is one list shared by all the calls.
    def _collect(self, node, letters_so_far, results):
        #If a word ends at this node, the letters so far are a complete word.
        if node.is_word:
            results.append(letters_so_far)
        #Going deeper into every child. 
        #A node with no children has nothing to loop over, so the calls stop there.
        for letter, child in node.children.items():
            self._collect(child, letters_so_far + letter, results)

    def words_with_prefix(self,prefix):
        node = self.find_node(prefix)
        if node is None:
            return []
        results = []
        #Starting from the prefix node with the prefix itself as the letters so far, so the words come back whole.
        self._collect(node, prefix, results)
        return results
    

        


    
    