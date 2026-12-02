function toggleMenu() {
    document.querySelector("nav").classList.toggle("open");
}


// Order Now button dabane par product ka naam form me aa jayega
function order(product) {
    const messageBox = document.getElementById("message");

    if (messageBox) {
        messageBox.value = "Order: " + product;
    }

    const form = document.getElementById("orderForm");

    if (form) {
        form.scrollIntoView({
            behavior: "smooth"
        });
    }
}


// Order form submit
async function sendMessage(e) {
    e.preventDefault();

    const name = document.getElementById("name").value;
    const phone = document.getElementById("phone").value;
    const msg = document.getElementById("message").value;

    const formData = new FormData();

    formData.append("name", name);
    formData.append("mobile", phone);
    formData.append("product", msg);
    formData.append("quantity", "1");

    try {

        const response = await fetch("/order", {
            method: "POST",
            body: formData
        });

        if (response.ok) {
            alert("Order successfully database me save ho gaya ✅");

            document.getElementById("name").value = "";
            document.getElementById("phone").value = "";
            document.getElementById("message").value = "";

        } else {
            alert("Order save nahi hua ❌");
        }

    } catch (error) {

        console.error(error);

        alert("Server se connection nahi ho raha ❌");
    }
}