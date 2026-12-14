fn main() {
    let mut v: Vec<i32> = Vec::with_capacity(4);
    v.extend([1, 2, 3, 4]); // len 4, cap 4: the buffer is full
    let first: *const i32 = &v[0]; // a raw pointer escapes the borrow checker
    v.push(5); // no room: realloc moves the buffer and frees the old one
    println!("{}", unsafe { *first }); // reads freed memory: undefined behaviour
}
